"""Execute one registered wave after its preflight. Load replay.py for independent checks."""
import argparse
import json
import lzma
import os
from pathlib import Path
import subprocess
import time

os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1",
                  RAYON_NUM_THREADS="1")

import numpy as np
from replay import GRID, require, review, sha

ORIGINAL = "c7d1683030aa7aaccc19a699b01ff4791c134394"
SOURCE = "792f1e28e6b40f3b5a996d70d6b15b060e687b15"


def run(driver, plan, target):
    cfg = json.loads(plan.read_bytes())
    require(cfg["source"] in (ORIGINAL, SOURCE) and sha(driver.read_bytes()) == cfg["binary"], "release")
    n, windows, frame = cfg["n"], cfg["windows"], cfg["frame"]
    require(n in GRID and windows in (4, 8) and
            (frame == "rest" or (frame == "boost" and n <= 16 and windows == 4)), "case")
    workers = 4 if n <= 16 else 8
    require(workers == cfg["workers"], "workers")
    target.mkdir(exist_ok=False)
    cells = target/"cells.bin"
    cmd = [driver.resolve(), str(n), str(windows), frame, str(workers), cells]
    start = time.monotonic()
    proc = subprocess.run(cmd, capture_output=True, timeout=3000)
    elapsed = time.monotonic()-start
    (target/"ticks.txt").write_bytes(proc.stdout)
    (target/"stderr.txt").write_bytes(proc.stderr or b"no stderr\n")
    proc.check_returncode()
    require(not proc.stderr, "unexpected solver diagnostics")
    raw = cells.read_bytes()
    (target/"cells.xz").write_bytes(lzma.compress(raw, preset=3))
    record = review(n, windows, frame, proc.stdout.decode("ascii"), raw)
    record.update(binary=cfg["binary"], source=cfg["source"], plan=sha(plan.read_bytes()),
                  workers=workers, numpy=np.__version__, seconds=elapsed)
    with (target/"measurement.json").open("x") as stream:
        print(json.dumps(record, sort_keys=True, allow_nan=False), file=stream)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("driver", type=Path)
    p.add_argument("plan", type=Path)
    p.add_argument("target", type=Path)
    a = p.parse_args()
    run(a.driver, a.plan, a.target)
