"""Attribute L1 changes from signed records, without another search or fit."""

import json
import math
import os
from pathlib import Path
import tarfile
import tempfile

import numpy as np

from audit_screen import cubic_words, report
from joint import TOL
from m2c_localized_refinement import BACKGROUND, field_values
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from review import decode, lower_bound, quadratic, verify_metrics
from run_case import geometry


HERE = Path(__file__).resolve().parent
AXIAL = HERE.parent / "irregular-components/axial"


def masks(mesh, sampled):
    active = np.any(sampled != 0., axis=1)
    adjacent = np.zeros_like(active)
    l, r = mesh["left"], mesh["right"]
    adjacent[l[active[r]]] = True
    adjacent[r[active[l]]] = True
    return dict(nonzero=active, adjacent=~active & adjacent, other=~(active | adjacent))


def losses(v, target, base, field, groups):
    error = base-BACKGROUND-target
    change = field-base
    lengths = np.linalg.norm(error, axis=1)
    change_norm = np.linalg.norm(change, axis=1)
    different = np.linalg.norm(field-BACKGROUND-target, axis=1)-lengths
    # Right derivative of sum v |e+t*d| at t=0. At an exact match
    # a positive increment costs its full norm, in any direction.
    slope = np.divide(np.sum(error*change, axis=1), lengths,
                      out=change_norm.copy(), where=lengths != 0.)
    require(np.all(sum(mask.astype(int) for mask in groups.values()) == 1), "cell partition")

    def total(mask):
        return dict(cells=int(mask.sum()), volume=math.fsum(v[mask]),
                    moved_l1=math.fsum((v*change_norm)[mask]),
                    physical_l1_change=math.fsum((v*different)[mask]),
                    right_slope=math.fsum((v*slope)[mask]))

    rows = {k: total(mask) for k, mask in groups.items()}
    row = total(np.ones(len(v), dtype=bool))
    for k in row:
        require(abs(row[k]-math.fsum(x[k] for x in rows.values())) <= TOL, "partition totals")
    require(row["right_slope"] <= row["physical_l1_change"]+TOL, "L1 convexity")
    return dict(total=row, regions=rows)


def attribution(archive, family, row):
    n = row["n"]
    case, mesh, _, fitted, _, _, target = geometry(family, n)
    v = mesh["vol"]/math.fsum(mesh["vol"])
    groups = masks(mesh, field_values(mesh, tuple(case["exponents"]), 2))

    def read(name):
        return archive.extractfile(f"{family}-n{n}/"+name).read()

    base, q0 = cubic_words(read("native.bin"), row["cubic_output_sha256"], n)
    field, q = decode(read("screen-native.bin"), row["observation"]["output"], n)
    require(np.array_equal(base, fitted["field"]), "matched raw cubic")
    result = losses(v, target["average"], base, field, groups)
    require(abs(result["total"]["physical_l1_change"]-row["physical_l1_change"]) <= TOL,
            "screened L1 change")
    output = dict(screened=result)
    if n == 16:
        witness = json.loads((AXIAL / "audit.json").read_text())["families"][family]
        path = AXIAL / (family+".tar.gz")
        require(sha(path) == witness["archive_sha256"] and witness["binary_sha256"] == row["binary_sha256"]
                and witness["all_three_and_l1"], "axial identity")
        with tarfile.open(path) as other:
            raw = other.extractfile("witness-native.bin").read()
        b, response = decode(raw, witness["delivered"]["output"], n)
        verify_metrics(v, b, response, target["average"], witness["witness"])
        verify_metrics(v, base, q0, target["average"], witness["baseline"])
        output["axial_with_reference"] = losses(v, target["average"], base, b, groups)
    lines = {op: quadratic(v, q0[:, i], q[:, i]) for i, op in enumerate(DIVERGENCES[:2])}
    return output, lines


def diagnose():
    path = HERE / "observations.tar.gz"
    frozen = json.loads((HERE / "audit.json").read_text())
    require(report(path) == frozen, "repeat original audit")
    result = dict(archive_sha256=sha(path), families={})
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as work, tarfile.open(path) as archive:
        try:
            os.chdir(work)
            for family in MONOMIALS:
                (coarse, first), (fine, last) = [attribution(archive, family, row)
                                                for row in frozen["families"][family]["levels"]]
                lines = {}
                for op in first:
                    delta = last[op]-first[op]
                    # Minimum of the quadratic on the nonnegative ray.
                    a, b, c = delta
                    on_ray = float(a) if b >= 0. and c >= 0. else lower_bound(delta)
                    lines[op] = dict(difference_of_squares=delta.tolist(), minimum_on_positive_ray=on_ray)
                result["families"][family] = dict(n8=coarse, n16=fine, common_multiplier=lines)
        finally:
            os.chdir(old)
    return result


if __name__ == "__main__":
    print(json.dumps(diagnose(), sort_keys=True, indent=2, allow_nan=False))
