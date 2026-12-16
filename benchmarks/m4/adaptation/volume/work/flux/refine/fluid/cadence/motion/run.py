"""Run one gas and motion control after replaying its own baseline."""
import argparse
import json
import lzma
import os
from pathlib import Path
import subprocess
import time

os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                  OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1")
from paths import BINARY, CLOCKS, GROUPS, SOURCE, measure, require, sha


def encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False) + "\n").encode()


def read(path, group, schedule, binary):
    folder = path / f"{group}-{schedule}"
    raw = lzma.decompress((folder / "trace.xz").read_bytes())
    receipt = json.loads((folder / "receipt.json").read_bytes())
    require(receipt["binary"] == binary and receipt["source"] == SOURCE
            and receipt["group"] == group and receipt["schedule"] == schedule
            and receipt["workers"] == 4 and 0 < receipt["seconds"] < 1200
            and receipt["trace"] == sha(raw), "run identity")
    report = measure(group, schedule, raw)
    require(encode(report) == (folder / "report.json").read_bytes(), "changed replay")
    return report


def run(root, driver, digest, group, schedule):
    require(sha(driver.read_bytes()) == digest == BINARY, "driver")
    require(os.environ.get("SLURM_CPUS_PER_TASK", "4") == "4", "four CPUs")
    method = CLOCKS[schedule][0]
    parent = None if schedule == "B" else read(root, group, "B", digest)
    folder = root / f"{group}-{schedule}"
    folder.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    proc = subprocess.run([str(driver.resolve()), "smooth", f"{group}-{method}", "2", "4"],
                          capture_output=True, timeout=1200)
    seconds = time.monotonic() - start
    (folder / "trace.xz").write_bytes(lzma.compress(proc.stdout, preset=4))
    if proc.stderr:
        (folder / "stderr.txt").write_bytes(proc.stderr)
        raise ValueError("driver stderr")
    proc.check_returncode()
    report = measure(group, schedule, proc.stdout)
    if parent:
        require(parent["opening"] == report["opening"], "initial state")
        if schedule == "D" and parent["motion"]:
            require(parent["motion"][0]["first"] == report["motion"][0]["first"], "first velocities")
    receipt = dict(binary=digest, source=SOURCE, group=group, schedule=schedule, workers=4,
                   seconds=seconds, trace=report["trace"])
    (folder / "receipt.json").write_bytes(encode(receipt))
    (folder / "report.json").write_bytes(encode(report))
    print(group, schedule, seconds, report["totals"]["gd"], report["totals"]["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("driver", type=Path)
    parser.add_argument("digest")
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("schedule", choices=CLOCKS)
    args = parser.parse_args()
    run(args.root, args.driver, args.digest, args.group, args.schedule)
