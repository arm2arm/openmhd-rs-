"""Compare active CPU masks and solver outputs at several rank/thread ratios."""

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

if not __debug__:
    raise RuntimeError("Enable assertions for the benchmark")
base = Path.cwd()
job = os.environ["SLURM_JOB_ID"]
root = base / ("gas-" + job)
root.mkdir()
sweep = sys.argv[1:] == ["--sweep"]
if sys.argv[1:] and not sweep:
    raise SystemExit("layouts.py [--sweep]")


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024**2), b""):
            digest.update(chunk)
    return digest.hexdigest()


def calculation(ranks, threads):
    path = root / (str(ranks) + "x" + str(threads))
    path.mkdir()
    nodes = 1 if ranks == 1 else 2
    command = [
        "srun",
        "--mpi=pmix_v4",
        "--cpu-bind=cores",
        "--exact",
        "--kill-on-bad-exit=1",
        "--nodes=" + str(nodes),
        "--ntasks=" + str(ranks),
        "--ntasks-per-node=" + str(ranks // nodes),
        "--cpus-per-task=" + str(threads),
        "--error=rank-%t.log",
    ]
    if sweep:
        command += ["python3", "-B", str(base / "affinity.py")]
    command += [str(base / "planar-gas-mpi"), str(threads)]
    if not sweep and ranks == 1:
        assert threads == 1
        command.append("--reference")
    command += ["adaptive", "64", "0.02", str(base / "initial.csv"), str(base / "epochs.txt")]
    print("launch", ranks, threads, flush=True)
    t = time.monotonic()
    with (path / "epochs.log").open("w") as log:
        subprocess.run(
            command,
            stdout=log,
            check=True,
            cwd=path,
            timeout=4200,
            env=dict(os.environ, RAYON_NUM_THREADS=str(threads)),
        )
    sec = time.monotonic() - t
    stats = []
    masks = set()
    for i in range(ranks):
        lines = (path / f"rank-{i}.log").read_text()
        binding = None
        if sweep:
            (binding,) = [
                json.loads(line.split(" ", 1)[1])
                for line in lines.splitlines()
                if line.startswith("binding ")
            ]
            assert len(binding["cpus"]) == threads
            onhost = {(binding["node"], c) for c in binding["cpus"]}
            assert not masks.intersection(onhost)
            masks.update(onhost)
        m = re.findall(
            r"gas-mpi rank=(\d+) ranks=(\d+) threads=(\d+) work=(\d+) received=(\d+) exchange=([\d.]+) wall=([\d.]+)",
            lines,
        )
        assert len(m) == 1 and tuple(map(int, m[0][:3])) == (i, ranks, threads)
        stats.append(
            {
                "rank": i,
                "binding": binding,
                "work": int(m[0][3]),
                "received": int(m[0][4]),
                "exchange": float(m[0][5]),
                "seconds": float(m[0][6]),
            }
        )
    if sweep:
        assert len({n for n, c in masks}) == nodes and len(masks) == ranks * threads
    if sweep or ranks > 1:
        assert all(s["work"] > 0 and (ranks == 1 or s["received"] > 0) for s in stats)
    lines = (path / "epochs.log").read_text().splitlines()
    assert len(lines) == 72 and lines[-1].startswith("epoch 72 ")
    rows = list(csv.DictReader((path / "steps.csv").read_text().splitlines()))
    assert float(rows[-1]["a"]) == 1 and int(rows[-1]["cells"]) > 4096
    keys = ["mass_error", "energy_error", "momentum_error", "gcl", "remap"]
    errors = {k: max(float(r[k]) for r in rows) for k in keys}
    assert (
        all(float(r[k]) >= 0 for r in rows for k in keys)
        and max(errors.values()) < 1e-8
        and min(float(r["min_pressure"]) for r in rows) > 0
    )
    return {
        "ranks": ranks,
        "threads": threads,
        "nodes": nodes,
        "rank_stats": stats,
        "wall": sec,
        "frames": checksum(path / "frames.bin"),
        "ledger": checksum(path / "steps.csv"),
        "steps": len(rows),
        "cells": int(rows[-1]["cells"]),
        "epochs": len(lines) + 1,
        "errors": errors,
        "peak_final": float(rows[-1]["peak"]),
        "bytes": sum(s["received"] for s in stats),
    }


assert checksum("initial.csv") == "a26675b69512e8d5e7abe97cef84e63445e1def4a6bef80b7c32d1dbaf3aca7e"
assert checksum("epochs.txt") == "fa4d1ea04171e6914ad37f2528cb696ef0cd38a1390950362a19ca146d195f7c"
report = {
    "job": job,
    "hosts": os.environ["SLURM_JOB_NODELIST"],
    "revision": Path("gas-revision").read_text().strip(),
    "binary": checksum("planar-gas-mpi"),
    "initial_sha256": checksum("initial.csv"),
    "epochs_sha256": checksum("epochs.txt"),
    "compiler": subprocess.check_output(["rustc", "-V"], text=True).strip(),
    "mpi": subprocess.check_output(["mpicc", "--showme:version"], text=True).strip(),
    "profile": "adaptive",
    "cap": 0.02,
    "launcher": "srun --mpi=pmix_v4 --cpu-bind=cores",
    "curve": "peano-hilbert",
    "runs": [],
}
baseline = report
if sweep:
    baseline = json.loads(Path("gas-baseline.json").read_bytes())
    for k in ["revision", "binary", "initial_sha256", "epochs_sha256", "profile", "cap", "curve"]:
        assert baseline[k] == report[k]
    report["baseline"] = baseline["job"]
layouts = (
    [(1, 8), (1, 24), (1, 48), (2, 48), (4, 24), (8, 12), (16, 6), (24, 4), (48, 2), (96, 1)]
    if sweep
    else [(1, 1), (96, 1), (8, 12)]
)
for ranks, threads in layouts:
    result = calculation(ranks, threads)
    report["runs"].append(result)
    result["matched"] = all(
        result[k] == baseline["runs"][0][k]
        for k in ["frames", "ledger", "steps", "cells", "epochs"]
    )
    (root / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(
        ranks,
        threads,
        result["matched"],
        result["wall"],
        result["steps"],
        result["cells"],
        result["frames"],
        flush=True,
    )
    assert result["matched"]
