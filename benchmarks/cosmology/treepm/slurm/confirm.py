"""Measure eight repeated forces in a single 96-rank job at the same epoch."""

import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

base = Path.cwd()
job = os.environ["SLURM_JOB_ID"]
out = base / ("confirm-" + job)
out.mkdir()
ref = json.loads((base / "tree-large.json").read_bytes())["multi"]
steps = 8
cmd = [
    "srun",
    "--exact",
    "--mpi=pmix_v4",
    "--cpu-bind=cores",
    "--kill-on-bad-exit=1",
    "--nodes=2",
    "--ntasks=96",
    "--ntasks-per-node=48",
    "--cpus-per-task=1",
    "--error=rank-%t.log",
    "python3",
    "-B",
    str(base / "affinity.py"),
    str(base / "tree-confirm"),
    "64",
    "paired",
    "--repeat",
    str(steps),
]
t = time.monotonic()
run = subprocess.run(cmd, cwd=out, check=True, stdout=subprocess.PIPE, text=True, timeout=600)
wall = time.monotonic() - t
print("wall", wall, flush=True)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tokens(line):
    return dict(word.split("=", 1) for word in line.split())


summary = []
for i, line in enumerate(run.stdout.strip().splitlines()):
    path = out / ("field.bin" if not i else f"field-{i}.bin")
    diag = tokens(line)
    require(
        all(diag[k] == ref["diag"][k] for k in ("input", "pairs", "exact", "groups", "ranks")),
        "counts",
    )
    summary.append({"diag": diag, "field": sha(path)})
require(len(summary) == steps, "iteration count")
require(all(s["field"] == ref["sha256"] for s in summary), "force hash")
stats = []
for rank in range(96):
    lines = (out / f"rank-{rank}.log").read_text().splitlines()
    row = {}
    for prefix, count in [("setup", 1), ("tree", steps), ("iteration", steps), ("runtime", 1)]:
        data = [tokens(l.split(" ", 1)[1]) for l in lines if l.startswith(prefix + " ")]
        require(len(data) == count and all(int(v["rank"]) == rank for v in data), "rank")
        row[prefix] = data
    require(
        all(int(v["pairs"]) == int(ref["stats"][rank]["tree"]["pairs"]) for v in row["tree"]),
        "owner",
    )
    stats.append(row)
report = {
    "job": job,
    "baseline": ref["sha256"],
    "revision": Path("confirm-revision").read_text().strip(),
    "binary": sha(base / "tree-confirm"),
    "runner": sha(base / "confirm.py"),
    "wall": wall,
    "summary": summary,
    "stats": stats,
}
(out / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
print(stats[0]["runtime"], stats[0]["setup"], flush=True)
for step in stats[0]["iteration"]:
    print(step, flush=True)
