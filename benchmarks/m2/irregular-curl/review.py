"""Recompute the first refinement and two post-run diagnostics from saved bytes."""

from hashlib import sha256
import io
import json
import math
from pathlib import Path
import struct
import sys
import tarfile

import numpy as np

from m2c_polynomial_reference import PLATEAU, SUPPORT
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from replay import (BACKGROUND, B_SCALE, CUBIC, CUBIC_SHA, REFERENCE, REFERENCE_SHA,
                    ROOT, original)


ANALYTIC = ROOT / "all-analytic-divergence/original-three-operator-response.tar.gz"
ANALYTIC_SHA = "6800b9cc15b03abbb83657d467f59f10fa7bebe8432f2030c65a6ae8dc92fa11"


def read_case(archives, family, n):
    results, references, cubic, analytic = archives
    label = f"{family}-n{n}"
    row = json.loads(results.extractfile(label + "/result.json").read())
    reference, target = original(references, label + "-reference")
    profile, fitted = original(cubic, "cases/" + label + "-shared-cubic-compact-metric")
    prefix = label + "-average/outputs/"
    response = json.loads(analytic.extractfile(prefix + "result.json").read())
    arrays = analytic.extractfile(prefix + "observations.npz").read()
    require(row["n"] == n and row["family"] == family
            and reference["metric_input_sha256"] == profile["metric_input_sha256"]
            == row["metric_input_sha256"] == response["case"]["metric_input_sha256"]
            and reference["observations_sha256"] == response["case"]["inputs"]["reference.npz"]
            and row["original_cubic_sha256"] == profile["native_sha256"]
            and sha256(arrays).hexdigest() == response["arrays_sha256"], "fixture mismatch")
    with np.load(io.BytesIO(arrays), allow_pickle=False) as exact:
        require(np.array_equal(exact["volume"], target["volume"])
                and np.array_equal(fitted["volume"], target["volume"]), "cell order or volume mismatch")
        analytic_div = exact["analytic"]

    raw = results.extractfile(label + "/step-native.bin").read()
    tags = (b"periodic-external-field-divergence-v1", b"external", b"delivered-b-v1")
    header = b"".join(struct.pack("<Q", len(tag)) + tag for tag in tags) + struct.pack("<Q", n**3)
    require(sha256(raw).hexdigest() == row["corrected_observation"]["output"]
            and raw.startswith(header), "corrected native output mismatch")
    values = np.frombuffer(raw[len(header):], dtype="<f8").reshape(n**3, 6)
    return row, target, fitted, analytic_div, values


def regions(q, volume, centroids, n):
    """Two separate partitions of the same volume-weighted squared RMS."""
    radius = np.linalg.norm(centroids % 1 - 0.5, axis=1)
    transition = (radius > PLATEAU) & (radius < SUPPORT)
    total = np.sum(volume * q**2)
    shared = np.arange(n)
    low = np.minimum(shared, n-shared) <= 4
    low_cube = low[:, None, None] & low[None, :, None] & low[None, None, :]
    # The generators use row-major i,j,k order. These are index modes.
    samples = (np.sqrt(volume) * q).reshape((n, n, n))
    power = abs(np.fft.fftn(samples, norm="ortho"))**2
    require(abs(power.sum() - total) <= 1e-12, "Parseval mismatch")
    return dict(total=float(total), transition=float(np.sum((volume*q**2)[transition])),
                beyond_coarse_nyquist=float(np.sum(power[~low_cube])))


def quadratic(q, corrected, volume):
    """Coefficients of the mean square at a fraction t of the applied step."""
    delta = corrected - q
    return np.array([math.fsum(volume * x) for x in (q*q, 2*q*delta, delta*delta)])


def minimum(coefficients):
    constant, linear, square = coefficients
    require(square > 0, "a finite strict quadratic minimum is needed")
    return float(constant - linear**2/(4*square))


def level(archives, family, n):
    row, target, fitted, analytic, values = read_case(archives, family, n)
    v = target["volume"] / math.fsum(target["volume"])
    ref = target["average"]
    scale = math.fsum(w * math.hypot(*b) for w, b in zip(v, ref))
    changes, spectra = {}, {}
    before, after = fitted["divergence"], values[:, 3:]
    for tag, b, d in (("baseline", fitted["field"], before), ("corrected", values[:, :3], after)):
        fluctuation = b - BACKGROUND
        error = math.fsum(w * math.hypot(*x) for w, x in zip(v, fluctuation - ref))
        mean = max(abs(math.fsum(v*x)) for x in fluctuation.T) / B_SCALE
        signed = math.fsum(v*d[:, 1]) / B_SCALE
        record = row[tag]
        require(abs(error - record["physical_l1"]) <= 1e-12
                and abs(error/scale - record["normalized_l1"]) <= 1e-12
                and mean <= 1e-9 and abs(signed) <= 1e-12, "field error or budget mismatch")
        for key, q in zip(DIVERGENCES, d.T):
            require(abs(math.sqrt(math.fsum(v*q*q)) - record["rms"][key]) <= 1e-12,
                    "native RMS mismatch")
    for key, q, q0, q1 in zip(DIVERGENCES, analytic.T, before.T, after.T):
        spectra[key] = {label: regions(x, v, target["centroids"], n)
                        for label, x in (("analytic", q), ("baseline", q0), ("corrected", q1))}
        if key in ("cell_ls", "face_mean"):
            changes[key] = quadratic(q0, q1, v)
    require(abs(math.sqrt(minimum(changes["face_mean"])) - row["certificate"]["minimum_face_rms"])
            <= 1e-12, "line residual mismatch")
    return row, changes, spectra


def compare(archives, family):
    coarse, first, low = level(archives, family, 8)
    fine, second, high = level(archives, family, 16)
    require(coarse["binary_sha256"] == fine["binary_sha256"], "different native programs")
    damping, growth = {}, {}
    for key in DIVERGENCES:
        growth[key] = {}
        for tag in low[key]:
            growth[key][tag] = {part: high[key][tag][part] - value
                                for part, value in low[key][tag].items()}
        if key in first:
            difference = second[key] - first[key]
            damping[key] = dict(fine_minimum_minus_coarse_original_rms=(
                math.sqrt(minimum(second[key])) - math.sqrt(first[key][0])),
                fine_minus_coarse_ms_coefficients=difference.tolist(),
                minimum_ms_difference=minimum(difference))
    return dict(levels=[coarse, fine], linear_damping=damping, mean_square_growth=growth,
                strictly_decreasing={key: fine["corrected"]["rms"][key] < coarse["corrected"]["rms"][key]
                                     for key in DIVERGENCES})


def main(path):
    require(sha(REFERENCE) == REFERENCE_SHA and sha(CUBIC) == CUBIC_SHA
            and sha(ANALYTIC) == ANALYTIC_SHA, "reference archive digest")
    with tarfile.open(path) as results, tarfile.open(REFERENCE) as reference, \
            tarfile.open(CUBIC) as cubic, tarfile.open(ANALYTIC) as analytic:
        archives = results, reference, cubic, analytic
        rows = {family: compare(archives, family) for family in MONOMIALS}
    print(json.dumps(dict(observations_sha256=sha(path), families=rows, whole_cf_space=False),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
