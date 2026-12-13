#!/usr/bin/env python3
"""Verify the exact half-time prefix and gate the separate one-tff HLLD pair."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from check import END, LIMITS, PARAMETERS, Gates, paired_results, parse, require
from compare_hlld import HALF_WIDTHS, plot, trajectory


HERE = Path(__file__).resolve().parent
REG = json.loads((HERE / "one-tff-registration.json").read_text())
HLLD_ARCHIVE = HERE / "evidence/20261211-hlld"
PRESSURE_ARCHIVE = HERE / "evidence/20261211"
HISTORICAL_VERDICT = HLLD_ARCHIVE / "verdict.json"
ONE_TFF = END * REG["end_free_fall_fraction"] / PARAMETERS["free_fall_fraction"]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def archived_stream(directory, case):
    case_dir = directory / case
    raw = gzip.decompress((case_dir / "stdout.txt.gz").read_bytes())
    receipt = json.loads((case_dir / "run.json").read_text())
    require(receipt["returncode"] == 0 and digest(raw) == receipt["stdout_sha256"],
            f"Historical {case} stream digest differs")
    return raw


def check_replays(root):
    for method, archive in (("hlld", HLLD_ARCHIVE), ("pressure", PRESSURE_ARCHIVE)):
        for case in ("gravity", "control"):
            directory = root / f"half-{method}-{case}"
            path = directory / "outputs/stdout.txt"
            raw = (path.read_bytes() if path.is_file()
                   else gzip.decompress((directory / "stdout.txt.gz").read_bytes()))
            require(raw == archived_stream(archive, case), f"Default {method} {case} differs")


def half_prefix(path):
    lines = path.read_bytes().splitlines(keepends=True)
    tag = b"midpoint_metric "
    indices = [i for i, line in enumerate(lines) if line.startswith(tag)]
    require(indices and indices == list(range(indices[0], indices[-1] + 1)),
            f"{path}: missing or split midpoint budget")
    return (b"".join(lines[:indices[0]])
            + b"".join(b"metric " + lines[i][len(tag):] for i in indices))


def reproduce_half(preflight, paths):
    expected = HISTORICAL_VERDICT.read_bytes()
    require(digest(expected) == REG["half_tff_hlld_verdict_sha256"],
            "Archived half-time HLLD verdict digest differs")
    checks = {}
    with tempfile.TemporaryDirectory(prefix="cloud-half-tff-") as directory:
        halves = []
        for name, path in paths.items():
            raw = half_prefix(path)
            require(raw == archived_stream(HLLD_ARCHIVE, name),
                    f"{name}: first-half record differs from the archived HLLD run")
            temp = Path(directory) / (name + ".txt")
            temp.write_bytes(raw)
            halves.append(temp)
            checks[name] = dict(prefix_sha256=digest(raw), exact=True)
        reduced = subprocess.run(
            [sys.executable, HERE / "check.py", "--preflight", preflight, *halves],
            capture_output=True,
        )
        require(reduced.returncode == 1 and reduced.stdout == expected,
                "Half-time HLLD gate verdict differs from the archived failure")
    return dict(cases=checks, verdict_sha256=digest(expected), verdict_identical=True)


def first_above(samples, values, fractional_floor):
    for i, (row, value) in enumerate(zip(samples[1:], values[1:]), 1):
        fraction = value / values[0] - 1
        if fraction > 0 and fraction >= fractional_floor:
            return dict(frame=i, time=row["time"], time_over_tff=row["time"] / ONE_TFF,
                        accepted_steps=row["steps"], density=value, fractional_gain=fraction)
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--preflight", type=Path, required=True)
    parser.add_argument("--replay-dir", type=Path)
    parser.add_argument("--plot", type=Path)
    parser.add_argument("gravity", type=Path)
    parser.add_argument("control", type=Path)
    args = parser.parse_args()
    require(digest((HERE / "registration.json").read_bytes()) == REG["physical_registration_sha256"]
            and digest((HERE / "hlld-registration.json").read_bytes()) == REG["hlld_registration_sha256"],
            "An inherited registration differs from the extension freeze")
    require(HALF_WIDTHS == REG["diagnostics"]["fixed_centered_cube_half_widths_in_cloud_radii"],
            "Fixed cube definitions differ")
    if args.replay_dir:
        check_replays(args.replay_dir)
    paths = dict(gravity=args.gravity, control=args.control)
    half = reproduce_half(args.preflight, paths)
    records = {name: parse(path, allow_midpoint=True) for name, path in paths.items()}
    require(all(record[2][-1][0] == ONE_TFF for record in records.values()),
            "An endpoint differs from one initial free-fall time")
    gates = Gates()
    result = paired_results(gates, parse(args.preflight), **records,
                           end=ONE_TFF, snapshots=REG["output_intervals"] + 1)
    first = records["gravity"][2][0][2]
    cohort = [i for i, c in enumerate(first) if math.hypot(*c[:3]) < PARAMETERS["core_radius"]]
    trajectories = {}
    for case, record in records.items():
        data = trajectory(record, cohort, True)
        rows = data["samples"]
        densities = [row["mean_core_density"] for row in rows]
        data["first_sample_above_initial_core_density"] = first_above(rows, densities, 0)
        data["first_sample_reaching_core_density_floor"] = first_above(
            rows, densities, LIMITS["core_density_gain_from_initial_min"],
        )
        data["first_samples_above_fixed_cube_initial_density"] = [
            first_above(rows, [row["fixed_cube_density"][i] for row in rows], 0)
            for i in range(len(HALF_WIDTHS))
        ]
        trajectories[case] = data
    if args.plot:
        plot({"hlld_" + case: values for case, values in trajectories.items()}, args.plot)
    return gates.report(registration_id=REG["id"], **result, first_half=half,
                        fixed_cube_half_widths=HALF_WIDTHS, trajectories=trajectories)


if __name__ == "__main__":
    raise SystemExit(main())
