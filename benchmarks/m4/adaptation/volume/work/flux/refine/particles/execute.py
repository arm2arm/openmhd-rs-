"""Run a registered gas and particle wave, checking the earlier d=8 control when used."""
import argparse
import json
import lzma
import os
from pathlib import Path
import subprocess
import time

# Apply before importing NumPy. The driver creates a private four-worker pool.
os.environ.update(OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
                  OMP_NUM_THREADS="1", RAYON_NUM_THREADS="1")
from sample import CASES, SOURCE, SampleReplay
from replay import LEVELS, require, sha


def run(binary, configuration, out):
    settings = json.loads(configuration.read_bytes())
    case, level = settings["case"], settings["level"]
    require(case in CASES and level in LEVELS, "registered case")
    require(settings["source"] == SOURCE and settings["binary"] == sha(binary.read_bytes()),
            "release identity")
    control = settings["control"]
    dense = "d16-sub2" in case
    if dense:
        require(control is None, "unexpected reference for 4096 particles")
    else:
        require(isinstance(control, str) and len(control) == 64, "missing 512-particle control")
    previous = settings["previous"]
    if level == 2:
        require(previous and previous["case"] == case and previous["level"] == 1
                and previous["entropy_decreases"] == 0 and max(previous["errors"].values()) <= 1e-10
                and all(previous["errors"][k] <= 1e-12 for k in
                        ("slab", "particle diagonal", "particle energy split")), "first level did not pass")
    else:
        require(previous is None, "unexpected predecessor")
    out.mkdir(exist_ok=False)
    start = time.monotonic()
    proc = subprocess.run([str(binary.resolve()), "smooth", case, str(level), "4"],
                          capture_output=True, timeout=1200)
    elapsed = time.monotonic()-start
    (out/"trace.xz").write_bytes(lzma.compress(proc.stdout, preset=4))
    (out/"stderr.txt").write_bytes(proc.stderr or b"no stderr\n")
    proc.check_returncode()
    if not dense:
        require(sha(proc.stdout) == control, "512-particle control changed")
    report = SampleReplay(case, level).measure(proc.stdout)
    if previous:
        require(report["initial"]["particle_hash"] == previous["initial"]["particle_hash"],
                "particle sample changed between steps")
    (out/"report.json").write_text(json.dumps(report, sort_keys=True, allow_nan=False)+"\n")
    receipt = dict(case=case, level=level, control=control, team=4, seconds=elapsed, source=SOURCE,
                   binary=settings["binary"], trace=sha(proc.stdout),
                   settings=sha(configuration.read_bytes()), report=sha((out/"report.json").read_bytes()))
    (out/"receipt.json").write_text(json.dumps(receipt, sort_keys=True, allow_nan=False)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("settings", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.binary, args.settings, args.output)
