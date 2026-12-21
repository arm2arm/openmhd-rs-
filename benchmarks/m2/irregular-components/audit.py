"""Identify the part of each signed response contributed by departures from constant Bz."""

import argparse
import json
import math
import tarfile
from pathlib import Path

import numpy as np

from joint import TOL, Operators
from m2c_localized_divergence_response import observe
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from review import decode, verify_metrics
from run_case import BACKGROUND, B_SCALE, gap, geometry, metrics
from run_witness import limits


def split(field):
    require(field.ndim == 2 and field.shape[1] == 3 and np.isfinite(field).all(), "field")
    plane = field.copy()
    plane[:, 2] = BACKGROUND[2]
    return plane, field - plane


def budget(weights, total, plane, vertical, caps):
    require(total.shape == plane.shape == vertical.shape == (len(weights), 3),
            "signed response dimensions")
    result = {}
    gap(total, plane + vertical)
    for k, op in enumerate(DIVERGENCES):
        q, a, b = total[:, k], plane[:, k], vertical[:, k]
        full, planar, z = [math.fsum(weights*x*x) for x in (q, a, b)]
        cross = 2*math.fsum(weights*a*b)
        require(abs(full - (planar + z + cross)) <= TOL*max(1., full), "squared RMS")
        if op != "cell_ls":
            for value in (q, a, b):
                require(abs(math.fsum(weights*value)) <= TOL*B_SCALE, "signed face budget")
        result[op] = dict(full_rms=math.sqrt(full), plane_rms=math.sqrt(planar),
                          vertical_rms=math.sqrt(z), interaction=cross,
                          full_minus_cap=math.sqrt(full)-caps[op],
                          plane_minus_cap=math.sqrt(planar)-caps[op])
    return result


def audit(directory, family, program):
    packet = directory / (family + ".tar.gz")
    report = json.loads((directory / "review.json").read_text())["families"][family]
    require(report["archive_sha256"] == sha(packet), "archive digest")
    with tarfile.open(packet) as archive:
        raw = archive.extractfile("witness-native.bin").read()
        row = json.loads(archive.extractfile("result.json").read())
    require(all(report[k] == value for k, value in row.items()), "review and observations")
    field, q = decode(raw, row["delivered"]["output"], 16)
    caps = limits(family)
    case, mesh, cov, cubic, control, ref, target = geometry(family, 16)
    require(row["family"] == family and row["n"] == 16 and caps == row["caps"]
            and sha(program) == row["binary_sha256"]
            and control["metric_input_sha256"] == row["metrics_sha256"]
            and control["observations_sha256"] == row["cubic_sha256"]
            and ref["observations_sha256"] == row["reference_sha256"], "matched case")
    require(np.all(cubic["field"][:, 2] == BACKGROUND[2]), "original constant z field")
    ops = Operators(mesh)
    w = ops.v / math.fsum(ops.v)
    verify_metrics(w, field, q, target["average"], row["witness"])
    require(metrics(field, q, ops.v, target["average"]) == row["witness"], "archived metrics")
    plane, z = split(field)
    require(abs(math.fsum(w*z[:, 2])) < 1.e-9*B_SCALE, "vertical mean")
    Path("curl-profiles").symlink_to(program)
    p, _, prec = observe(mesh, cov, case, plane, "plane")
    d, _, drec = observe(mesh, cov, case, z, "vertical")
    checks = {name: gap(values, ops.apply(b, ops.limiter(b)))
              for name, b, values in (("plane", plane, p), ("z", z, d), ("full", field, q))}
    checks["additivity"] = gap(q, p+d)
    aux = metrics(plane, p, ops.v, target["average"])
    verify_metrics(w, plane, p, target["average"], aux)
    return dict(family=family, study=directory.name, sha256=sha(packet),
                observer=sha(program), plane=prec, vertical=drec, operator_gaps=checks,
                vertical_max=float(max(abs(z[:, 2]))),
                vertical_rms=math.sqrt(math.fsum(w*z[:, 2]**2)),
                full_relative_l1=row["witness"]["normalized_l1"],
                plane_relative_l1=aux["normalized_l1"], decomposition=budget(w, q, p, d, caps))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    result = audit(args.archive.resolve(strict=True), args.family, args.program.resolve(strict=True))
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
