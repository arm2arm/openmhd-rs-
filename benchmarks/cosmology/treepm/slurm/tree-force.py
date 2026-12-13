"""One independent Slurm force comparison. Use the same binary for both layouts."""

import array
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

BASE = Path.cwd()
JOB = os.environ["SLURM_JOB_ID"]
ROOT = BASE / ("tree-" + JOB)
ROOT.mkdir()
SIDE = int(sys.argv[1])


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokens(line):
    return dict(word.split("=", 1) for word in line.split())


def calculate(ranks):
    folder = ROOT / str(ranks)
    folder.mkdir()
    nodes = 2 if ranks > 1 else 1
    args = [
        "srun",
        "--exact",
        "--mpi=pmix_v4",
        "--cpu-bind=cores",
        "--kill-on-bad-exit=1",
        f"--nodes={nodes}",
        f"--ntasks={ranks}",
        f"--ntasks-per-node={ranks // nodes}",
        "--cpus-per-task=1",
        "--error=rank-%t.log",
        "python3",
        "-B",
        str(BASE / "affinity.py"),
        str(BASE / "treepm-mpi"),
        str(SIDE),
        "reference" if ranks == 1 else "distributed",
    ]
    start = time.monotonic()
    run = subprocess.run(
        args, cwd=folder, check=True, stdout=subprocess.PIPE, text=True, timeout=1400
    )
    elapsed = time.monotonic() - start
    diag = tokens(run.stdout.strip())
    require(
        int(diag["side"]) == SIDE
        and int(diag["mesh"]) == 2 * SIDE
        and int(diag["particles"]) == SIDE**3
        and int(diag["ranks"]) == ranks,
        "dimensions",
    )
    require(max(abs(float(diag[k])) for k in ("momentum", "closure")) < 1e-10, "budgets")
    stats = []
    cores = set()
    for i in range(ranks):
        lines = (folder / f"rank-{i}.log").read_text().splitlines()
        (binding,) = [
            json.loads(line.split(" ", 1)[1]) for line in lines if line.startswith("binding ")
        ]
        require(len(binding["cpus"]) == 1, "affinity")
        cores.add((binding["node"], binding["cpus"][0]))
        (row,) = [tokens(line[5:]) for line in lines if line.startswith("tree ")]
        require(int(row["rank"]) == i and int(row["pairs"]) > 0, "idle rank")
        stats.append({"binding": binding, "tree": row})
    require(len(cores) == ranks and len({n for n, _ in cores}) == nodes, "placement")
    if ranks == 96:
        require(
            all(sum(n == node for n, _ in cores) == 48 for node in ("nnew001", "nnew002")),
            "core counts",
        )
    for k in ("pairs", "exact", "groups"):
        require(
            sum(int(row["tree"][k]) for row in stats) == int(diag[k]), "inconsistent rank counts"
        )
    field = folder / "field.bin"
    require(field.stat().st_size == 56 * SIDE**3, "field size")
    print(ranks, elapsed, diag, flush=True)
    return {"ranks": ranks, "wall": elapsed, "diag": diag, "stats": stats, "sha256": sha(field)}


def field(ranks):
    data = array.array("d")
    with (ROOT / str(ranks) / "field.bin").open("rb") as stream:
        data.fromfile(stream, 7 * SIDE**3)
    if sys.byteorder != "little":
        data.byteswap()
    require(all(math.isfinite(x) for x in data), "nonfinite field")
    return data


def comparison():
    a, b = field(1), field(96)
    result = {}
    for name, columns in [("short", [0, 1, 2]), ("potential", [3]), ("total", [4, 5, 6])]:
        sq = math.fsum((a[i] - b[i]) ** 2 for col in columns for i in range(col, len(a), 7))
        denom = math.fsum(a[i] ** 2 for col in columns for i in range(col, len(a), 7))
        result[name] = math.sqrt(sq / denom)
    return result


binary = sha(BASE / "treepm-mpi")
revision = (BASE / "tree-revision").read_text().strip()
require(SIDE in [16, 64], "size")
if SIDE == 64:
    pilot = json.loads((BASE / "tree-pilot.json").read_bytes())
    require(
        pilot["passed"]
        and pilot["binary"] == binary
        and pilot["revision"] == revision
        and pilot["side"] == 16,
        "unverified pilot",
    )
report = {
    "job": JOB,
    "hosts": os.environ["SLURM_JOB_NODELIST"],
    "side": SIDE,
    "binary": binary,
    "revision": revision,
    "curve": "peano-hilbert",
    "theta": 0.3,
    "epsilon": 0.02,
    "compiler": subprocess.check_output(["rustc", "-V"], text=True).strip(),
    "mpi": subprocess.check_output(["mpicc", "--showme:version"], text=True).strip(),
    "runner": sha(BASE / "tree-force.py"),
    "one": calculate(1),
    "multi": calculate(96),
}
r, t = report["one"]["diag"], report["multi"]["diag"]
delta = comparison()
delta["energy"] = abs(float(t["energy"]) / float(r["energy"]) - 1)
report["relative"] = delta
report["passed"] = all(t[k] == r[k] for k in ("input", "pairs", "exact", "groups")) and all(
    math.isfinite(x) and x < 1e-10 for x in delta.values()
)
print(report["passed"], delta, flush=True)
(ROOT / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
require(report["passed"], "comparison")
