"""Generate or replay one static compatible-flux control."""

import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np

from audit import HERE, supports
from identity import chart, measure
from m2b_o02 import face_divergence
from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values, third_polygon_moments
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions
from moments import native_face_basis
from run_case import magnetic, originals


def cubic_trace(mesh, samples, rows, covariance, third):
    jets = []
    for keys, coefficients in rows:
        values = samples[keys[:, 0], 2]
        jet = coefficients.T @ (values-values[0])
        jet[0] += values[0]
        jets.append(jet)
    result = np.empty(len(covariance))
    for j, (l, r) in enumerate(zip(mesh["left"], mesh["right"])):
        x = mesh["face"][j]
        dl = x-mesh["cell"][l]
        dr = x-(mesh["cell"][r]+mesh["image"][j])
        result[j] = .5*(jets[l] @ native_face_basis(dl, covariance[j], third[j])
                        + jets[r] @ native_face_basis(dr, covariance[j], third[j]))
    return result


def run(family, n, trace_path, program=None):
    audit = json.loads((HERE / f"n{n}.json").read_text())
    profile, original, _, _ = originals(family, n)
    sites = positions(n, "seed1")
    mesh, vertices, groups = irregular_with_ridges(n, sites)
    samples = field_values(mesh, tuple(MONOMIALS[family]), 2)
    pieces = list(polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)))
    covariance = np.empty((len(mesh["area"]), 3, 3))
    third = np.empty((len(covariance), 10))
    for ix, d, e, area, cov in pieces:
        covariance[ix] = cov
        third[ix] = third_polygon_moments(d, e, area, mesh["normal"][ix])
    packet = encode_fields(mesh, samples, BACKGROUND, covariance)
    require(sha256(packet).hexdigest() == profile["metric_input_sha256"]
            and sha256(b"M2CCUB01"+third.astype("<f8").tobytes()).hexdigest()
            == profile["third_moment_input_sha256"] == audit["pins"]["third_sha256"]
            and np.array_equal(mesh["vol"], original["volume"]), "original field and face geometry")
    if program is not None:
        rows, digest = supports(program, packet, n**3)
        require(digest == audit["pins"]["support_sha256"], "verified Rust cubic coefficients")
        trace = cubic_trace(mesh, samples, rows, covariance, third)
        with trace_path.open("xb") as stream:
            stream.write(trace.astype("<f8").tobytes())
    raw = trace_path.read_bytes()
    require(len(raw) == 8*len(mesh["area"]), "one scalar per face")
    trace = np.frombuffer(raw, dtype="<f8")
    potential = np.zeros_like(mesh["normal"])
    potential[:, 2] = trace
    field, pairing = magnetic(mesh, potential)
    q = original["divergence"]
    gap = float(abs(field-original["field"]).max()/B_SCALE)
    independent = float(abs(face_divergence(mesh, field)-q[:, 1]).max()/B_SCALE)
    require(max(gap, independent, pairing) <= 1.e-12, "native Stokes or arithmetic mismatch")
    rms = {name: math.sqrt(math.fsum(mesh["vol"]*x*x)) for name, x in zip(DIVERGENCES, q.T)}
    closure = measure(mesh, chart(mesh, pieces), trace, samples, original["field"])
    return dict(n=n, family=family, native=profile["native_sha256"], metric=profile["metric_input_sha256"],
                support=audit["pins"]["support_sha256"], trace=sha(trace_path), native_rms=rms,
                scaled_stokes_gap=gap, scaled_arithmetic_gap=independent, scaled_pairing=pairing, **closure)


def verify(directory):
    families = {}
    for family in MONOMIALS:
        levels = []
        for n in (8, 16):
            path = directory/f"{family}-n{n}"
            row = run(family, n, path/"trace.bin")
            require(row == json.loads((path/"result.json").read_text()), "altered flux identity")
            levels.append(row)
        first, last = (row["native_rms"] for row in levels)
        families[family] = {op: last[op] < first[op] for op in DIVERGENCES}
    print(json.dumps(dict(decreasing=families, whole_cf_space=False), indent=2, allow_nan=False))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("--support", type=Path)
    cli.add_argument("--family", choices=MONOMIALS)
    cli.add_argument("--n", type=int, choices=(8, 16))
    args = cli.parse_args()
    if args.support and args.family and args.n:
        out = args.directory/f"{args.family}-n{args.n}"
        out.mkdir()
        result = run(args.family, args.n, out/"trace.bin", args.support)
        (out/"result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    elif not any((args.support, args.family, args.n)):
        verify(args.directory)
    else:
        cli.error("supply all three case arguments or none to verify")
