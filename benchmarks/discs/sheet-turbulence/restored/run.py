"""On REANA, execute exactly one restored hydro case, with a new output directory."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from checkpoints import check

SOLVER = "9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba"
CASES = ("2-10-512-1", "2-20-512-1", "2-50-512-1", "53-20-512-1", "53-50-512-1")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def execute(stage, case):
    if stage not in ("pre", "full") or case not in CASES or digest(Path("solver")) != SOLVER:
        raise ValueError("unregistered run")
    g, tau, grid, seed = case.split("-")
    gamma = "5/3" if g == "53" else g
    trial = stage == "pre"
    timeout, end, hours = ("900", "0.25", "0.2") if trial else ("72900", "600", "20")
    cpus = sorted(os.sched_getaffinity(0))
    threads = str(min(16, len(cpus)))
    os.environ["RAYON_NUM_THREADS"] = threads
    args = ["timeout", timeout, "./solver", gamma, tau, grid, seed, end, hours, threads, "run"]
    folder = Path("run")
    folder.mkdir()
    data = dict(stage=stage, case=case, args=args, binary=SOLVER, cpus=cpus)
    Path("start.json").write_text(json.dumps(data, sort_keys=True))
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    data.update(rc=result.returncode, log=result.stdout)
    if result.returncode:
        print(json.dumps(data))
        raise RuntimeError("native run failed")
    state, table = folder / "restart.bin", folder / "history.tsv"
    data.update(history=table.read_text(), history_sha256=digest(table))
    data["checkpoint"] = check(state, data)
    data["maps"] = {p.name: digest(p) for p in sorted(folder.glob("map-*.bin"))}
    print(json.dumps(data, sort_keys=True, allow_nan=False))
    if trial and not result.stdout.startswith("COMPLETE "):
        raise ValueError("incomplete preflight")


if __name__ == "__main__":
    execute(*sys.argv[1:])
