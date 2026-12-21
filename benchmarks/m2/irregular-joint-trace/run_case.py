"""Run one joint control. Fixture reader adapted from the prior trace test at d053d65b."""

import argparse
import gzip
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import tarfile

import numpy as np
import scipy

from m2c_localized_divergence_response import observe
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values, get_geometry
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments

from joint import Operators, TOL


ROOT = Path(__file__).resolve().parents[3] / "tests/reference/m2c_shared_face_localized"
REFERENCE = ROOT / "refinement-references/observed-localized-references.tar.gz"
CUBIC = ROOT / "cubic-support/original-cubic-support-study.tar.gz"
REFERENCE_SHA = "3a33d223d0f1c2d94aff8e06441868c07efe6b88ea4c83fef290362eb233c219"
CUBIC_SHA = "0ad2c13326100080d442a8a4bd2bf85b81174fd5376f201155dc7e0001ec0e77"


def original(archive, prefix):
    report = json.loads(archive.extractfile(prefix + "/outputs/result.json").read())
    raw = archive.extractfile(prefix + "/outputs/observations.npz").read()
    require(report["passed"] and sha256(raw).hexdigest() == report["observations_sha256"],
            "unverified original measurements")
    with np.load(io.BytesIO(raw), allow_pickle=False) as arrays:
        return report, {k: arrays[k] for k in arrays.files}


def fixtures(family, n):
    require(sha(REFERENCE) == REFERENCE_SHA and sha(CUBIC) == CUBIC_SHA, "original archive digests")
    label = f"{family}-n{n}"
    with tarfile.open(REFERENCE) as ref:
        words = ref.extractfile(f"generators/{n}.gz").read()
        reference, target = original(ref, label + "-reference")
    with tarfile.open(CUBIC) as profiles:
        control, fitted = original(profiles, "cases/" + label + "-shared-cubic-compact-metric")
    case = control["case"]
    require(case["support"] == "cubic-compact-metric" and case["operator"] == "shared"
            and case["reference_output"] == reference["observations_sha256"]
            and case["exponents"] == MONOMIALS[family] and case["n"] == n
            and case["mesh"] == "seed1" and case["component"] == 2 and case["mean"] == BACKGROUND
            and case["generator_sha256"] == sha256(gzip.decompress(words)).hexdigest()
            and control["metric_input_sha256"] == reference["metric_input_sha256"]
            and reference["reference_uncertainty"] <= 1e-5, "inconsistent fixture")
    Path("generator-words.gz").write_bytes(words)
    return case, control, fitted, reference, target


def metrics(field, divergence, volume, analytic):
    require(field.shape == divergence.shape == analytic.shape == (len(volume), 3)
            and np.isfinite(field).all() and np.isfinite(divergence).all(), "invalid native arrays")
    fluctuation = field - BACKGROUND
    error = float(np.average(np.linalg.norm(fluctuation - analytic, axis=1), weights=volume))
    target = float(np.average(np.linalg.norm(analytic, axis=1), weights=volume))
    mean = float(np.max(abs(np.average(fluctuation, weights=volume, axis=0)))) / B_SCALE
    signed = np.average(divergence, weights=volume, axis=0) / B_SCALE
    require(mean <= 1e-9 and max(abs(signed[1:])) <= 1e-12, "mean field or signed face sum")
    rms = np.sqrt(np.average(divergence**2, weights=volume, axis=0))
    return dict(physical_l1=error, normalized_l1=error/target, scaled_mean_error=mean,
                scaled_signed_means=dict(zip(DIVERGENCES, signed.tolist())),
                rms=dict(zip(DIVERGENCES, rms.tolist())))


def geometry(family, n):
    case, control, fitted, reference, target = fixtures(family, n)
    mesh, vertices, groups = get_geometry(case)
    require(np.array_equal(mesh["vol"], target["volume"]) and np.array_equal(mesh["vol"], fitted["volume"])
            and np.array_equal(mesh["cell"], target["centroids"]), "original geometry words")
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
    a = field_values(mesh, tuple(case["exponents"]), 2)
    raw = encode_fields(mesh, a, BACKGROUND, covariance)
    require(sha256(raw).hexdigest() == control["metric_input_sha256"], "metric packet words")
    return dict(case, threads=1), mesh, covariance, fitted, control, reference, target


def gap(a, b):
    value = float(np.max(abs(a-b))) / B_SCALE
    require(value <= TOL, "native operator gap")
    return value


def run(program, family, n):
    case, mesh, covariance, fitted, control, reference, target = geometry(family, n)
    Path("curl-profiles").symlink_to(program)
    base = fitted["field"]
    baseline, _, original_record = observe(mesh, covariance, case, base, "baseline")
    ops = Operators(mesh)
    alpha = ops.limiter(base)
    checks = dict(original=gap(baseline, fitted["divergence"]), frozen=gap(ops.apply(base, alpha), baseline),
                  adjoints=ops.check_adjoint(alpha))
    # No analytic field or reference enters the step.
    new, prediction, certificate = ops.step(base, alpha)
    observed, _, changed_record = observe(mesh, covariance, case, new, "step")
    fresh = ops.limiter(new)
    checks.update(linear=gap(prediction[:, :2], observed[:, :2]),
                  fresh=gap(ops.apply(new, fresh), observed))
    predicted = np.sqrt(np.average(prediction**2, weights=ops.v, axis=0))
    return dict(family=family, n=n, faces=len(covariance), numpy=np.__version__, scipy=scipy.__version__,
                binary_sha256=sha(program), generator_sha256=case["generator_sha256"],
                metric_input_sha256=control["metric_input_sha256"], cubic_output_sha256=control["native_sha256"],
                original_observation=original_record, changed_observation=changed_record, checks=checks,
                reference_uncertainty=reference["reference_uncertainty"], certificate=certificate,
                frozen_rms=dict(zip(DIVERGENCES, predicted.tolist())),
                max_alpha_change=float(np.max(abs(fresh-alpha))),
                corrected=metrics(new, observed, ops.v, target["average"]),
                baseline=metrics(base, baseline, ops.v, target["average"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path, help="path to the m2c-curl-profiles example")
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("output", type=Path, help="new directory for this case")
    args = parser.parse_args()
    binary = args.program.resolve(strict=True)
    args.output.mkdir()
    os.chdir(args.output)
    result = run(binary, args.family, args.n)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
