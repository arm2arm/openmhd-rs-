"""Compare predictions sealed before any field or direction is read."""

import argparse
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import tarfile
import tempfile

import numpy as np

from attribute import AXIAL, HERE, masks
from audit_screen import cubic_words
from joint import Operators, TOL
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields
from predict import withheld
from review import decode
from run_case import gap, geometry


def sensitivity(v, error, delta):
    return math.fsum(w*(float(e@d)/math.hypot(*e) if e.any() else math.hypot(*d))
                     for w, e, d in zip(v, error, delta))


def score(v, actual, proxy, directions):
    def inner(a, b):
        return math.fsum(v*np.sum(a*b, axis=1))

    a, b = [math.sqrt(inner(x, x)) for x in (actual, proxy)]
    alignment = inner(actual, proxy)/(a*b) if a*b else None
    tests = {}
    for key, d in directions.items():
        seen = sensitivity(v, actual, d)
        predicted = sensitivity(v, proxy, d)
        tests[key] = dict(observed=seen, predicted=predicted, same_sign=seen*predicted > 0.)
    return dict(observed_rms=a, predicted_rms=b, cosine=alignment, slopes=tests)


def case_score(predictions, saved, family, source, check):
    n = source["n"]
    prefix = f"{family}-n{n}/"
    record = json.loads(predictions.extractfile(prefix+"result.json").read())
    require(all(record[key] == source[key] for key in
                ("n", "family", "binary_sha256", "generator_sha256",
                 "metric_input_sha256", "third_moment_input_sha256")), "same source and mesh")
    case, mesh, covariance, cubic, _, _, target = geometry(family, n)
    sampled = field_values(mesh, tuple(case["exponents"]), 2)
    predicted, controls = withheld(mesh["cell"], mesh["vol"], sampled)
    packet = encode_fields(mesh, sampled-predicted, [0.]*3, covariance)
    require(sha256(packet).hexdigest() == record["residual_sha256"] and controls == record["controls"],
            "withheld sample replay")
    raw = predictions.extractfile(prefix+"prediction.bin").read()
    fluctuation, q = cubic_words(raw, record["output_sha256"], n)
    ops = Operators(mesh)
    v = ops.v/math.fsum(ops.v)
    record["operator_gap"] = gap(ops.apply(fluctuation, ops.limiter(fluctuation)), q)
    record["mean"] = max(abs(math.fsum(v*x)) for x in fluctuation.T)/B_SCALE
    record["signed"] = max(abs(math.fsum(v*x)) for x in q[:, 1:].T)/B_SCALE
    require(record["mean"] <= 1.e-9 and record["signed"] <= TOL and not fluctuation[:, 2].any(),
            "fluctuating curl budgets")
    initial = cubic["field"]
    actual = initial-BACKGROUND-target["average"]
    raw = saved.extractfile(prefix+"screen-native.bin").read()
    field, _ = decode(raw, source["observation"]["output"], n)
    directions = dict(screened=field-initial)
    if n == 16:
        witness = json.loads((AXIAL / "audit.json").read_text())["families"][family]
        with tarfile.open(AXIAL / (family+".tar.gz")) as archive:
            raw = archive.extractfile("witness-native.bin").read()
        field, _ = decode(raw, witness["delivered"]["output"], n)
        directions["axial_with_reference"] = field-initial
    result = score(v, actual, -fluctuation, directions)
    record["total"] = result
    record["regions"] = {}
    for name, mask in masks(mesh, sampled).items():
        local = score(v*mask, actual, -fluctuation, directions)
        record["regions"][name] = local
        for key, measured in local["slopes"].items():
            require(abs(measured["observed"]-check[key]["regions"][name]["right_slope"]) <= TOL,
                    "independent regional derivative")
    for key, measured in result["slopes"].items():
        require(abs(measured["observed"]-check[key]["total"]["right_slope"]) <= TOL,
                "independent total derivative")
    record["eligible"] = (result["cosine"] is not None and result["cosine"] > 0.
                          and all(s["same_sign"] for s in result["slopes"].values()))
    return record


def compare(path):
    audit = json.loads((HERE / "audit.json").read_text())
    check = json.loads((HERE / "attribution.json").read_text())
    earlier = HERE / "observations.tar.gz"
    require(sha(earlier) == check["archive_sha256"] == audit["archive_sha256"], "same frozen data")
    old = Path.cwd()
    rows = []
    with tempfile.TemporaryDirectory() as work, tarfile.open(path) as predictions, tarfile.open(earlier) as saved:
        expected = {f"{family}-n{n}/{item}" for family in MONOMIALS for n in (8, 16)
                    for item in ("result.json", "prediction.bin")}
        require(sorted(predictions.getnames()) == sorted(expected)
                and all(a.isfile() for a in predictions.getmembers()), "four complete predictions")
        try:
            os.chdir(work)
            for family in MONOMIALS:
                for source in audit["families"][family]["levels"]:
                    previous = check["families"][family]["n"+str(source["n"])]
                    rows.append(case_score(predictions, saved, family, source, previous))
        finally:
            os.chdir(old)
    return dict(archive_sha256=sha(path), cases=rows, eligible=all(r["eligible"] for r in rows))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.archive), indent=2, allow_nan=False, sort_keys=True))
