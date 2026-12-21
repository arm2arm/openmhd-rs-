"""Signed changes in raw divergence RMS on the localized 8³ and 16³ meshes."""

from hashlib import sha256
import io
import json
import math
from pathlib import Path
import tarfile

import numpy as np

from m2c_localized_divergence_residuals import EXPONENTS, OPERATORS, paired, require


ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m2c_shared_face_localized"
PINS = {
    "paired-divergence-residuals/original/verification.json":
        "2aa4c901af52da9d99671757d4ced3affb6ba814bea97effbf50cffd75512a4c",
    "refinement-references/observed-localized-references.tar.gz":
        "3a33d223d0f1c2d94aff8e06441868c07efe6b88ea4c83fef290362eb233c219",
    "cubic-support/original-cubic-support-study.tar.gz":
        "0ad2c13326100080d442a8a4bd2bf85b81174fd5376f201155dc7e0001ec0e77",
    "all-analytic-divergence/original-three-operator-response.tar.gz":
        "6800b9cc15b03abbb83657d467f59f10fa7bebe8432f2030c65a6ae8dc92fa11",
}
BACKGROUND = [0.3, -0.2, 0.4]
SCALE = 1 / 0.35
TOL = 2.e-14


def close(x, y, label):
    require(abs(x - y) <= TOL, label)


def matching_volumes(v, *others):
    require(np.all(v > 0) and abs(math.fsum(v)-1) < 1.e-12
            and all(np.array_equal(v, x) for x in others), "same positive volume words")


def inner(v, a, b):
    return math.fsum(v * a * b) / math.fsum(v)


def project(v, a, b):
    """The fitted response b resolved along and perpendicular to pattern a."""
    aa = inner(v, a, a)
    require(aa > 0., "nonzero reference pattern")
    gain = inner(v, a, b) / aa
    u = b - gain * a
    power = inner(v, u, u)
    close(inner(v, a, u), 0., "volume orthogonality")
    close(gain**2 * aa + power, inner(v, b, b), "orthogonal powers")
    return gain, power


def response(v, a, b, arithmetic):
    # For limited faces these are differences of independently limited values.
    e = b - a
    aa, ee, bb = inner(v, a, a), inner(v, e, e), inner(v, b, b)
    cross = 2 * inner(v, a, e)
    close(aa + ee + cross, bb, "signed squared norm")
    gain, orthogonal = project(v, a, b)
    _, other = project(v, arithmetic, b)
    return dict(raw=math.sqrt(bb), analytic_power=aa, error_power=ee, interaction=cross,
                gain=gain, orthogonal_power=orthogonal, outside_arithmetic_rms=math.sqrt(other))


def change(coarse, fine):
    """Convert both exact power partitions into signed raw RMS changes."""
    total = fine["raw"] + coarse["raw"]
    require(total > 0, "positive sum of RMS values")
    difference = fine["raw"] - coarse["raw"]
    signed = {k: (fine[k] - coarse[k])/total for k in ("analytic_power", "error_power", "interaction")}
    a0, a1 = coarse["analytic_power"], fine["analytic_power"]
    g0, g1 = coarse["gain"]**2, fine["gain"]**2
    resolved = dict(analytic=(g1+g0)*(a1-a0)/(2*total), gain=(a1+a0)*(g1-g0)/(2*total),
                    orthogonal=(fine["orthogonal_power"]-coarse["orthogonal_power"])/total)
    close(math.fsum(signed.values()), difference, "signed RMS change")
    close(math.fsum(resolved.values()), difference, "resolved RMS change")
    return dict(raw_change=difference, signed=signed, resolved=resolved,
                fine_orthogonal_rms=math.sqrt(fine["orthogonal_power"]),
                strictly_decreasing=difference < 0.)


def read(path, case, pin=None):
    prefix = case + "/outputs/"
    with tarfile.open(ROOT/path) as archive:
        raw = archive.extractfile(prefix + "result.json").read()
        packed = archive.extractfile(prefix + "observations.npz").read()
    row = json.loads(raw)
    digest = sha256(packed).hexdigest()
    require(digest == row.get("observations_sha256", row.get("arrays_sha256")), "recorded array")
    if pin:
        require(digest == pin["arrays_sha256"] and sha256(raw).hexdigest() == pin["result_sha256"],
                "paired input hashes")
    with np.load(io.BytesIO(packed), allow_pickle=False) as data:
        return row, {k: data[k] for k in data.files}


def audit(v, data, arithmetic, signed):
    require(data.shape == (len(v), 3) and arithmetic.shape == v.shape and np.isfinite(data).all(),
            "finite diagnostic columns")
    gap = float(max(abs(data[:, 1] - arithmetic))) / SCALE
    require(gap <= 1.e-12, "independent arithmetic diagnostic")
    means = {}
    for j, op in enumerate(OPERATORS):
        means[op] = math.fsum(v * data[:, j]) / math.fsum(v)
        close(means[op], signed[op], "signed mean " + op)
        if op != "cell_ls":
            require(abs(means[op]) / SCALE <= 1.e-12, "paired signed flux budget")
    return dict(scaled_arithmetic_gap=gap, signed_means=means)


def level(family, record, pins):
    _, reference, profile, analytic = PINS
    n = record["n"]
    label = f"{family}-n{n}"
    ref, fields = read(reference, label + "-reference")
    fit, cubic = read(profile, "cases/" + label + "-shared-cubic-compact-metric", pins["profile"])
    truth, saved = read(analytic, label + "-average", pins["analytic"])
    t, c, r = truth["case"], fit["case"], ref["case"]
    require(pins["n"] == n == r["n"] == c["n"] and r == t["reference_case"]
            and ref["passed"] and fit["passed"] and truth["sensitivity_passed"]
            and r["exponents"] == c["exponents"] == EXPONENTS[family] and c["component"] == r["component"] == 2
            and r["mesh"] == c["mesh"] == "seed1" and r["mean"] == c["mean"] == BACKGROUND
            and c["operator"] == "shared" and c["support"] == "cubic-compact-metric" and t["sampling"] == "average"
            and fit["metric_input_sha256"] == t["metric_input_sha256"] == ref["metric_input_sha256"]
            and c["reference_output"] == ref["observations_sha256"] == t["inputs"]["reference.npz"]
            and fit["b_scale"] == ref["b_scale"] == SCALE, "registered sampling and geometry")
    v = fields["volume"]
    matching_volumes(v, saved["volume"], cubic["volume"])
    require(v.shape == (n**3,) and np.all(fields["uncertainty"] >= 0), "reference shapes")
    uncertainty = float(max(fields["uncertainty"])) / SCALE
    close(uncertainty, ref["reference_uncertainty"], "reference uncertainty")
    require(uncertainty <= 1.e-5, "bounded integration")
    a, b = saved["analytic"], cubic["divergence"]
    checks = {
        "analytic": audit(v, a, saved["arithmetic"],
                          {op: truth["observations"][op]["analytic"]["signed_mean"] for op in OPERATORS}),
        "cubic": audit(v, b, cubic["arithmetic_face_divergence"],
                       {op: fit["divergence"][op]["signed_mean"] for op in OPERATORS}),
    }
    mean_error = [math.fsum(v * x) / math.fsum(v) - g for x, g in zip(cubic["field"].T, BACKGROUND)]
    require(max(map(abs, mean_error)) / SCALE <= 1.e-9, "preserved harmonic mean")
    target = fields["average"] + BACKGROUND
    loss = float(np.average(np.linalg.norm(cubic["field"] - target, axis=1), weights=v))
    norm = float(np.average(np.linalg.norm(fields["average"], axis=1), weights=v))
    matched = paired(b, a, v, SCALE)
    rows = {}
    for j, op in enumerate(OPERATORS):
        row = response(v, a[:, j], b[:, j], b[:, 1])
        for key, value in matched[op].items():
            close(value, record["metrics"][op][key], "prior paired RMS " + key)
        close(row["raw"], matched[op]["fitted"], "raw RMS")
        close(math.sqrt(row["analytic_power"]), matched[op]["analytic"], "analytic RMS")
        close(math.sqrt(row["error_power"]), matched[op]["delta"], "diagnostic error RMS")
        rows[op] = dict(row, scaled_residual=matched[op]["scaled_delta"])
    return dict(n=n, cells=len(v), faces=fit["faces"], metric_sha256=fit["metric_input_sha256"],
                mean_error=mean_error, relative_L1=loss/norm, physical_L1=loss,
                scaled_reference_uncertainty=uncertainty, checks=checks, operators=rows)


def report():
    for path, digest in PINS.items():
        require(sha256((ROOT/path).read_bytes()).hexdigest() == digest, "archive " + path)
    prior = json.loads((ROOT/next(iter(PINS))).read_bytes())["ladders"]
    families = {}
    for family in EXPONENTS:
        case = prior[family + "-shared"]["result"]
        levels = [level(family, record, pins) for record, pins in
                  zip(case["observations"][:2], case["question"]["levels"][:2])]
        require([r["n"] for r in levels] == [8, 16], "first adjacent pair only")
        changes = {op: change(*(r["operators"][op] for r in levels)) for op in OPERATORS}
        families[family] = dict(levels=levels, changes=changes)
    return dict(inputs=PINS, families=families)


if __name__ == "__main__":
    print(json.dumps(report(), allow_nan=False, sort_keys=True, indent=2))
