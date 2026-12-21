"""Restrict a three-cap search to the original potential component."""

import argparse
import json
from pathlib import Path
import tarfile

import numpy as np

from m2c_reduce_localized_refinement import MONOMIALS, require
from nonlinear import Nonlinear
from review import decode
from run_case import BACKGROUND
from run_nonlinear import run
from verify_nonlinear import review
from verify_witness import load_trace


def project(x):
    out = np.zeros_like(x)
    out[2::3] = x[2::3]
    return out


class Axial(Nonlinear):
    def objective(self, x):
        loss, grad = super().objective(project(x))
        return loss, project(grad)


def require_axial(trace, field):
    require(np.all(trace[:, :2] == 0.), "non-axial trace")
    expected = np.full(len(field), BACKGROUND[2], dtype="<f8").tobytes()
    require(field[:, 2].astype("<f8").tobytes() == expected, "vertical field changed")


def inspect_record(record, trace_bytes, observation):
    trace = load_trace(trace_bytes, record["trace_sha256"], record["faces"])
    field, _ = decode(observation, record["delivered"]["output"], 16)
    require_axial(trace, field)
    z = record["z_component"]
    require(z["baseline"] == z["witness"] and z["witness"]["maximum"] == 0.,
            "constant vertical receipt")


def replay(directory, program):
    result = review(directory, program)
    for family, row in result["families"].items():
        with tarfile.open(directory / (family + ".tar.gz")) as archive:
            inspect_record(row, archive.extractfile("traces.bin").read(),
                           archive.extractfile("witness-native.bin").read())
    result["axial_trace_verified"] = True
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--family", choices=MONOMIALS)
    source.add_argument("--replay", type=Path)
    parser.add_argument("--program", type=Path)
    args = parser.parse_args()
    binary = args.program.resolve(strict=True) if args.program else None
    if args.replay:
        report = replay(args.replay.resolve(strict=True), binary)
    else:
        if not binary:
            parser.error("--family requires --program")
        report = run(binary, args.family, model=Axial)
        inspect_record(report, Path("traces.bin").read_bytes(), Path("witness-native.bin").read_bytes())
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
