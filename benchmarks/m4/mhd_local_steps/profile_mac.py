#!/usr/bin/env python3
"""Time the two registered short fixtures with matched Rayon allocations."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import time

from cases import BLAST, VORTEX, c03


CASES = (
    (BLAST, 16, "fixed", 1/256, 16),
    (VORTEX, 32, "fixed", 1/64, 8),
)


def profile(binary, argv, directory, label, threads, backoff):
    log = directory / (label + ".trace")
    err = directory / (label + ".stderr")
    start = time.monotonic()
    environment = dict(os.environ, OPENMHD_M4_TIMING="1", OMP_NUM_THREADS="1",
                       OPENBLAS_NUM_THREADS="1", RAYON_NUM_THREADS=str(threads))
    if backoff:
        environment["OPENMHD_M4_GLOBAL_BACKOFF"] = "1"
    with log.open("wb") as out, err.open("wb") as stderr:
        status = subprocess.run([binary, *argv], stdout=out, stderr=stderr,
                                env=environment).returncode
    wall = time.monotonic() - start
    diagnostics = err.read_bytes().splitlines()
    timed = [float(line.split()[1]) for line in diagnostics if line.startswith(b"M4_TIMING ")]
    retries = sum(int(line.split()[1]) for line in diagnostics if line.startswith(b"M4_CFL_RETRIES "))
    projections = faces = samples = mixed = 0
    with log.open("rb") as stream:
        for line in stream:
            row = line.split()
            if row[0] == b"LOCAL_EVENT":
                mixed += int(row[11])
                samples += int(row[12])
                faces += int(row[13])
                projections += int(row[14])
            elif row[0] == b"STAGE":
                faces += int(row[5])
                samples += int(row[5])
                projections += 1
            elif row[0] == b"C03_SNAPSHOT":
                break
    with log.open("rb") as stream:
        trace_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    if status == 0:
        log.unlink()
    return dict(status=status, wall_seconds=wall, steady_seconds=timed[0] if timed else None,
                projection_calls=projections, riemann_solves=faces,
                integrated_face_samples=samples, mixed_face_intervals=mixed, argv=argv,
                trace_sha256=trace_sha, backoff_retries=retries)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--threads", type=int, nargs="+", default=[1, 4, 8, 16])
    parser.add_argument("--modes", nargs="+", choices=[
        "local", "global-normal", "global-reference", "global-backoff",
    ], default=["local", "global-normal", "global-reference"])
    args = parser.parse_args()
    args.output.mkdir()
    binary = args.binary.resolve(strict=True)
    report_file = args.output / "timings.json"
    report = dict(platform=platform.platform(),
                  binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(), results={})
    for fixture, n, motion, end, cap in CASES:
        for threads in args.threads:
            name = f"{fixture}-{n}-{threads}"
            folder = args.output / name
            folder.mkdir()
            modes = {}
            for mode in args.modes:
                argv = c03(fixture, n, motion, end, 256 if mode == "global-reference" else cap,
                           mode == "local", threads=threads)
                modes[mode] = [profile(binary, argv, folder, f"{mode}-{i}", threads,
                                       mode == "global-backoff") for i in range(3)]
            seconds = {mode: statistics.median(r["steady_seconds"] for r in results)
                       for mode, results in modes.items()
                       if all(r["status"] == 0 and r["steady_seconds"] is not None for r in results)}
            speedup = {mode: t / seconds["local"] for mode, t in seconds.items()
                       if mode != "local" and "local" in seconds}
            wall = {mode: statistics.median(r["wall_seconds"] for r in results)
                    for mode, results in modes.items() if all(r["status"] == 0 for r in results)}
            report["results"][name] = dict(trials=modes, median_steady_seconds=seconds,
                                            steady_speedup=speedup, median_wall_seconds=wall,
                                            wall_speedup={mode: t / wall["local"] for mode, t in wall.items()
                                                          if mode != "local" and "local" in wall})
            report_file.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
            print(name, seconds, speedup, flush=True)


if __name__ == "__main__":
    main()
