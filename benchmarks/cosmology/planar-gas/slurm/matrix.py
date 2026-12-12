"""One node pair. Regenerate project inputs and check all published bytes."""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

if not __debug__:
    raise RuntimeError("Enable assertions for the benchmark")
BASE = Path.cwd()
sys.path.insert(0, str(BASE / "source/reana/m3"))
from mpi_case import arguments, make_inputs, require, scientific_checks, sha
from mpi_matrix import fixed

tasks = {
    "kdk": {"n": 1024, "steps": 4, "stride": 2},
    "lloyd": {"n": 5},
    "curl-flux3": {"n": 5, "clustered_dt": True},
    "alfven": {"n": 64, "ny": 64, "times": ["0.0009765625"]},
}


def execute(name, ranks, root):
    case = fixed(name, ranks, 1, reference=ranks == 1, **tasks[name])
    if name == "curl-flux3" and ranks > 1:
        case["interval"] = "0.0078125"
    work = root / (name + "-" + str(ranks))
    work.mkdir()
    os.chdir(work)
    make_inputs(case)
    nodes = 1 if ranks == 1 else 2
    cmd = [
        "srun",
        "--mpi=pmix_v4",
        "--cpu-bind=cores",
        "--exact",
        "--kill-on-bad-exit=1",
        "--nodes=" + str(nodes),
        "--ntasks=" + str(ranks),
        "--ntasks-per-node=" + str(ranks // nodes),
        "--cpus-per-task=1",
        "--error=rank-%t.log",
        str(BASE / "openmhd-mpi"),
        "1",
        "--curve",
        "peano-hilbert",
        *arguments(case, "out"),
    ]
    print("launch", name, ranks, flush=True)
    t = time.monotonic()
    subprocess.run(cmd, check=True, timeout=420)
    sec = time.monotonic() - t
    stats = []
    for i in range(ranks):
        lines = Path(f"rank-{i}.log").read_text()
        m = re.findall(
            r"openmhd-mpi rank=(\d+) ranks=(\d+) threads=1 work_items=(\d+) halo_bytes_received=(\d+) exchange_seconds=([\d.]+) total_seconds=([\d.]+) curve=PeanoHilbert",
            lines,
        )
        require(len(m) == 1 and (int(m[0][0]), int(m[0][1])) == (i, ranks), "rank identity")
        stats.append(
            {
                "rank": i,
                "work": int(m[0][2]),
                "bytes": int(m[0][3]),
                "exchange": float(m[0][4]),
                "seconds": float(m[0][5]),
            }
        )
    if ranks > 1:
        require(all(r["bytes"] > 0 and r["work"] > 0 for r in stats), "missing exchange")
    out = Path("out")
    diagnostics = scientific_checks(case, out)
    result = {
        "ranks": ranks,
        "stats": stats,
        "diagnostics": diagnostics,
        "wall": sec,
        "inputs": {p.name: sha(p.read_bytes()) for p in Path.cwd().glob("*.txt")},
        "outputs": {
            p.name: sha(p.read_bytes()) for p in out.iterdir() if p.name != "ownership.csv"
        },
        "active": sum(r["work"] > 0 for r in stats),
        "bytes": sum(r["bytes"] for r in stats),
    }
    Path("receipt.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    os.chdir(BASE)
    return result


root = BASE / ("run-" + os.environ["SLURM_JOB_ID"])
root.mkdir()
report = {
    "job": os.environ["SLURM_JOB_ID"],
    "hosts": os.environ["SLURM_JOB_NODELIST"],
    "binary": sha(Path("openmhd-mpi").read_bytes()),
    "revision": Path("revision").read_text().strip(),
    "compiler": subprocess.check_output(["rustc", "-V"], text=True).strip(),
    "mpi": subprocess.check_output(["mpicc", "--showme:version"], text=True).strip(),
    "launcher": "srun --mpi=pmix_v4 --cpu-bind=cores",
    "curve": "peano-hilbert",
    "cases": {},
}
for name in sys.argv[1:] or tasks:
    try:
        baseline = execute(name, 1, root)
        actual = execute(name, 96, root)
        ok = baseline["outputs"] == actual["outputs"] and baseline["inputs"] == actual["inputs"]
        report["cases"][name] = {"one": baseline, "multi": actual, "passed": ok}
        print(name, "match", ok, "active", actual["active"], "bytes", actual["bytes"], flush=True)
    except (ValueError, OSError, subprocess.SubprocessError) as e:
        print("failed", name, str(e), flush=True)
        report["cases"][name] = {"passed": False, "error": str(e)}
        os.chdir(BASE)
    (root / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False))
if not all(c["passed"] for c in report["cases"].values()):
    raise SystemExit(1)
