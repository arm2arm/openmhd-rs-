"""Execute one frozen smooth control with a single four-thread Rayon team."""
import argparse
import gzip
import json
import os
from pathlib import Path
import subprocess
import time

from audit import LEVELS, METHODS, MOTIONS, SOURCE, measure, require, sha


def run(binary, configuration, out):
    settings = json.loads(configuration.read_bytes())
    case = settings["case"]
    n = settings["level"]
    require(case in {f"{m}-{f}" for m in MOTIONS for f in METHODS} and n in LEVELS,
            "unregistered smooth case")
    require(settings["source"] == SOURCE and settings["binary"] == sha(binary.read_bytes()),
            "binary does not match the job")
    if n == 2:
        first = settings["previous"]
        require(first["case"] == case and first["level"] == 1 and not first["entropy_decreases"]
                and max(first["errors"].values()) <= 1e-10, "missing refinement prerequisite")
    env = dict(os.environ, RAYON_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    out.mkdir(exist_ok=False)
    start = time.monotonic()
    proc = subprocess.run([str(binary.resolve()), "smooth", case, str(n), "4"], env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
    elapsed = time.monotonic()-start
    (out/"trace.txt.gz").write_bytes(gzip.compress(proc.stdout, mtime=0))
    (out/"stderr.txt").write_bytes(proc.stderr or b"no stderr\n")
    proc.check_returncode()
    report = measure(proc.stdout.decode("ascii"), case, n)
    (out/"report.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False)+"\n")
    record = dict(source=SOURCE, binary=settings["binary"], case=case, level=n, seconds=elapsed,
                  team=4, trace=sha(proc.stdout), report=sha((out/"report.json").read_bytes()))
    (out/"receipt.json").write_text(json.dumps(record, sort_keys=True, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("settings", type=Path)
    parser.add_argument("output", type=Path)
    opts = parser.parse_args()
    run(opts.binary, opts.settings, opts.output)
