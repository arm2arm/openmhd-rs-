"""One four-worker wave per allocation, with a replayed predecessor for H/2."""
import argparse
import json
import lzma
import os
from pathlib import Path
import subprocess
import time

os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                  OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1")
from moving import CASES, SOURCE, Wave
from replay import LEVELS, require, sha


def encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False)+"\n").encode()


def read(root, case, level, binary):
    path = root/f"{case}-{level}"
    receipt = json.loads((path/"receipt.json").read_bytes())
    raw = lzma.decompress((path/"trace.xz").read_bytes())
    require(receipt["source"] == SOURCE and receipt["binary"] == binary
            and receipt["case"] == case and receipt["level"] == level
            and receipt["team"] == 4 and receipt["trace"] == sha(raw), "release or trace")
    report = Wave(case, level).measure(raw)
    require(encode(report) == (path/"report.json").read_bytes(), "changed replay")
    return report


def run(root, binary, digest, case, level):
    require(sha(binary.read_bytes()) == digest, "binary")
    require(case in CASES and level in LEVELS, "registered case")
    require(os.environ.get("SLURM_CPUS_PER_TASK", "4") == "4", "four CPUs")
    previous = read(root, case, 1, digest) if level == 2 else None
    path = root/f"{case}-{level}"
    path.mkdir(parents=True, exist_ok=False)
    start = time.monotonic()
    proc = subprocess.run([str(binary.resolve()), "smooth", case, str(level), "4"],
                          capture_output=True, timeout=1200)
    seconds = time.monotonic()-start
    (path/"trace.xz").write_bytes(lzma.compress(proc.stdout, preset=4))
    if proc.stderr:
        (path/"stderr.txt").write_bytes(proc.stderr)
    proc.check_returncode()
    report = Wave(case, level).measure(proc.stdout)
    if previous:
        require(report["initial"]["particle_hash"] == previous["initial"]["particle_hash"],
                "particle sample changed between steps")
    (path/"report.json").write_bytes(encode(report))
    receipt = dict(source=SOURCE, binary=digest, case=case, level=level,
                   team=4, seconds=seconds, trace=sha(proc.stdout))
    (path/"receipt.json").write_bytes(encode(receipt))
    print(case, level, seconds, report["totals"]["gd"], report["totals"]["total"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("binary", type=Path)
    parser.add_argument("digest")
    parser.add_argument("case", choices=CASES)
    parser.add_argument("level", type=int, choices=LEVELS)
    args = parser.parse_args()
    run(args.root, args.binary, args.digest, args.case, args.level)
