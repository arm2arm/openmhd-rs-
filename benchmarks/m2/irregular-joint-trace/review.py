"""Replay both native records per case and verify the actual first refinement."""

from hashlib import sha256
import json
import math
import os
from pathlib import Path
import struct
import sys
import tarfile
import tempfile

import numpy as np

from joint import Operators, TOL
from m2b_o02 import face_divergence
from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields
from run_case import gap, geometry


def decode(raw, output_hash, n):
    tags = (b"periodic-external-field-divergence-v1", b"external", b"delivered-b-v1")
    header = b"".join(struct.pack("<Q", len(tag)) + tag for tag in tags) + struct.pack("<Q", n**3)
    require(sha256(raw).hexdigest() == output_hash and raw.startswith(header), "native hash or header")
    data = np.frombuffer(raw[len(header):], dtype="<f8").reshape(n**3, 6)
    require(np.isfinite(data).all(), "finite field and native response")
    return data[:, :3], data[:, 3:]


def verify_metrics(v, b, q, reference, row):
    fluctuation = b - BACKGROUND
    loss = math.fsum(w * math.hypot(*x) for w, x in zip(v, fluctuation - reference))
    norm = math.fsum(w * math.hypot(*x) for w, x in zip(v, reference))
    mean = max(abs(math.fsum(v*x)) for x in fluctuation.T) / B_SCALE
    require(abs(loss - row["physical_l1"]) <= TOL and abs(loss/norm - row["normalized_l1"]) <= TOL
            and abs(mean - row["scaled_mean_error"]) <= TOL and mean <= 1.e-9, "field error and mean")
    for k, op in enumerate(DIVERGENCES):
        signed = math.fsum(v * q[:, k]) / B_SCALE
        rms = math.sqrt(math.fsum(v * q[:, k]**2))
        require(abs(rms-row["rms"][op]) <= TOL and abs(signed-row["scaled_signed_means"][op]) <= TOL,
                "signed response and RMS")
        if op != "cell_ls":
            require(abs(signed) <= TOL, "paired signed flux")


def quadratic(v, original, corrected):
    """Retrospective algebra for a linear diagnostic on the measured direction."""
    delta = corrected - original
    return np.array([math.fsum(v * x) for x in (original**2, 2*original*delta, delta**2)])


def lower_bound(poly):
    a, b, c = poly
    if c > 0.:
        return float(a - b*b/(4*c))
    if c == 0. and b == 0.:
        return float(a)
    return None  # The difference of two quadratics can be unbounded below.


def review(archive, family, n):
    label = f"{family}-n{n}"

    def read(name):
        return archive.extractfile(label + "/" + name).read()

    row = json.loads(read("result.json"))
    case, mesh, covariance, fitted, control, ref, target = geometry(family, n)
    require(row["family"] == family and row["n"] == n and row["faces"] == len(mesh["left"])
            and row["metric_input_sha256"] == control["metric_input_sha256"]
            and row["generator_sha256"] == case["generator_sha256"]
            and row["cubic_output_sha256"] == control["native_sha256"]
            and row["reference_uncertainty"] == ref["reference_uncertainty"], "fixture provenance")
    ops = Operators(mesh)
    v = ops.v / math.fsum(ops.v)
    alpha = ops.limiter(fitted["field"])
    ops.check_adjoint(alpha)
    changed, predicted, certificate = ops.step(fitted["field"], alpha)
    require(certificate == row["certificate"], "paired step replay")
    responses = []
    for key, prefix, tag, expect in (("baseline", "baseline", "original", fitted["field"]),
                                     ("corrected", "step", "changed", changed)):
        receipt = row[tag + "_observation"]
        b, q = decode(read(prefix+"-native.bin"), receipt["output"], n)
        require(sha256(encode_fields(mesh, b, BACKGROUND, covariance)).hexdigest() == receipt["input"]
                and np.array_equal(b, expect), "native input and replayed field words")
        gap(q, ops.apply(b, ops.limiter(b)))
        gap(q[:, 1], face_divergence(mesh, b))
        verify_metrics(v, b, q, target["average"], row[key])
        responses.append(q)
    before, after = responses
    gap(before, fitted["divergence"])
    gap(predicted[:, :2], after[:, :2])
    for j, op in enumerate(DIVERGENCES):
        require(abs(math.sqrt(math.fsum(v * predicted[:, j]**2)) - row["frozen_rms"][op]) <= TOL,
                "frozen prediction")
    row["physical_l1_change"] = row["corrected"]["physical_l1"] - row["baseline"]["physical_l1"]
    row["uncertainty_on_change"] = 2 * math.fsum(v * target["uncertainty"])
    lines = {op: quadratic(v, before[:, j], after[:, j]) for j, op in enumerate(DIVERGENCES[:2])}
    return row, lines


def family_report(archive, family):
    (coarse, first), (fine, last) = [review(archive, family, n) for n in (8, 16)]
    require(coarse["binary_sha256"] == fine["binary_sha256"], "same observer")
    verdicts = {}
    for key in ("baseline", "corrected"):
        a, b = coarse[key], fine[key]
        delta = {op: b["rms"][op] - a["rms"][op] for op in DIVERGENCES}
        verdicts[key] = dict(raw_rms_change=delta, strict_decrease=all(x < 0 for x in delta.values()),
                             adjacent_physical_order=math.log2(a["physical_l1"]/b["physical_l1"]))
    retrospective = {}
    for op in first:
        change = last[op] - first[op]
        retrospective[op] = dict(coarse=first[op].tolist(), fine=last[op].tolist(),
                                 min_common_squared_increase=lower_bound(change),
                                 min_fine_rms=math.sqrt(max(0., lower_bound(last[op]))))
    return dict(levels=[coarse, fine], comparisons=verdicts, retrospective=retrospective)


def report(path):
    archive = Path(path).resolve()
    old = Path.cwd()
    with tempfile.TemporaryDirectory() as work, tarfile.open(archive) as inputs:
        expected = {f"{family}-n{n}/{name}" for family in MONOMIALS for n in (8, 16)
                    for name in ("result.json", "baseline-native.bin", "step-native.bin")}
        require(sorted(inputs.getnames()) == sorted(expected), "four complete joint cases")
        try:
            os.chdir(work)
            families = {family: family_report(inputs, family) for family in MONOMIALS}
        finally:
            os.chdir(old)
    passed = all(row["comparisons"]["corrected"]["strict_decrease"] for row in families.values())
    return dict(archive_sha256=sha(archive), families=families, strict_first_refinement=passed,
                whole_cf_space=False)


if __name__ == "__main__":
    print(json.dumps(report(sys.argv[1]), sort_keys=True, indent=2, allow_nan=False))
