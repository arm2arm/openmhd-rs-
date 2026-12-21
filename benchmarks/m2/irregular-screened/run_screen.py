"""One isolated static case. No reference or other grid is read here."""

import argparse
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path

import numpy as np
import scipy

from joint import Operators
from m2c_localized_divergence_response import observe
from m2c_localized_refinement import BACKGROUND, fit_profile, get_geometry
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import ordered_polygons, polygon_moments, positions
from screen import OPTIONS, Screen, delivered


def run(program, family, n):
    words = positions(n, "seed1").astype("<f8").tobytes()
    Path("generator-words.gz").write_bytes(gzip.compress(words))
    case = dict(mesh="seed1", n=n, operator="shared", support="cubic-compact-metric",
                mean=BACKGROUND, binary_sha256=sha(program), threads=1)
    mesh, vertices, groups = get_geometry(case)
    Path("native.gz").write_bytes(gzip.compress(program.read_bytes()))
    cubic = fit_profile(case, mesh, vertices, groups, tuple(MONOMIALS[family]), 2)
    require(cubic["passed"] and cubic["scaled_mean_error"] <= 1.e-9, "cubic regeneration")
    with np.load("observations.npz", allow_pickle=False) as arrays:
        initial = arrays["field"]
    ops = Operators(mesh)
    trace, stats = Screen(ops, initial, BACKGROUND).solve()
    trace.astype("<f8").tofile("trace.bin")
    field = delivered(ops, initial, trace)
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
    _, _, observed = observe(mesh, covariance, case, field, "screen")
    return dict(n=n, family=family, binary_sha256=sha(program), generator_sha256=sha256(words).hexdigest(),
                metric_input_sha256=cubic["metric_input_sha256"], cubic_output_sha256=cubic["native_sha256"],
                third_moment_input_sha256=cubic["third_moment_input_sha256"], faces=len(trace),
                trace_sha256=sha("trace.bin"), observation=observed, options=OPTIONS, stats=stats,
                numpy=np.__version__, scipy=scipy.__version__)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.program.resolve(strict=True)
    args.output.mkdir()
    os.chdir(args.output)
    result = run(binary, args.family, args.n)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
