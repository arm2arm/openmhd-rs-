"""Replay a native cubic control and evaluate the frozen quartic trace on the same cells."""

import argparse
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import struct
import tarfile

import numpy as np

from audit import CUBIC, HERE, REFERENCE, geometry, supports
from check_evidence import check
from moments import correct, lifted_row
from m2c_localized_divergence_response import observe
from m2c_localized_refinement import BACKGROUND, B_SCALE, field_values
from m2c_reduce_localized_refinement import DIVERGENCES, MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields


def archived(path, prefix):
    with tarfile.open(path) as archive:
        row = json.loads(archive.extractfile(prefix + "/outputs/result.json").read())
        raw = archive.extractfile(prefix + "/outputs/observations.npz").read()
    require(row["passed"] and sha256(raw).hexdigest() == row["observations_sha256"],
            "invalid original observations")
    with np.load(io.BytesIO(raw), allow_pickle=False) as arrays:
        return row, {key: arrays[key] for key in arrays.files}


def originals(family, n):
    label = f"{family}-n{n}"
    ref, target = archived(REFERENCE, label + "-reference")
    profile, control = archived(CUBIC, "cases/" + label + "-shared-cubic-compact-metric")
    case = profile["case"]
    require(case["operator"] == "shared" and case["support"] == "cubic-compact-metric"
            and case["component"] == 2 and case["exponents"] == MONOMIALS[family]
            and case["mesh"] == "seed1" and case["n"] == n and case["mean"] == BACKGROUND
            and case["reference_output"] == ref["observations_sha256"]
            and ref["metric_input_sha256"] == profile["metric_input_sha256"]
            and ref["reference_uncertainty"] <= 1e-5
            and np.array_equal(target["volume"], control["volume"]), "inconsistent fixture")
    return profile, control, ref, target


def traces(mesh, fits, h, cov, third, fourth, samples, pin):
    cubic = np.empty((len(h), 3))
    quartic = np.empty_like(cubic)
    digest = sha256()
    for i, face in enumerate(mesh["face"]):
        keys, x, a = lifted_row(fits, mesh["cell"], face, mesh["left"][i], mesh["right"][i],
                                mesh["image"][i], cov[i], third[i], h[i])
        w, _, _ = correct(x, a, fourth[i])
        digest.update(struct.pack("<Q", len(w)))
        digest.update(keys.astype("<i8").tobytes())
        digest.update(w.astype("<f8").tobytes())
        # Periodic images use the potential of their real owner.
        values = samples[keys[:, 0]]
        cubic[i] = a @ values
        quartic[i] = w @ values
    require(digest.hexdigest() == pin, "quartic weights differ from the geometry audit")
    return cubic, quartic


def magnetic(mesh, trace):
    area_vector = mesh["area"][:, None] * mesh["normal"]
    exchange = np.cross(area_vector, trace)
    owners = np.column_stack((mesh["left"], mesh["right"]))
    integrated = np.zeros_like(mesh["cell"])
    np.add.at(integrated, owners.ravel(), np.stack((exchange, -exchange), axis=1).reshape(-1, 3))
    pairing = float(abs(integrated.sum(axis=0)).max()) / B_SCALE
    require(pairing <= 1e-12, "unbalanced Stokes exchange")
    return BACKGROUND + integrated / mesh["vol"][:, None], pairing


def observe_trace(mesh, trace, cov, target, tag):
    field, pairing = magnetic(mesh, trace)
    selection = dict(mean=BACKGROUND, threads=1)
    div, _, receipt = observe(mesh, cov, selection, field, tag)
    v = mesh["vol"]
    fluctuation = field - BACKGROUND
    mean = float(abs(np.average(fluctuation, weights=v, axis=0)).max()) / B_SCALE
    signed = np.average(div, weights=v, axis=0) / B_SCALE
    require(mean <= 1e-9 and abs(signed[1]) <= 1e-12, "mean field or signed face budget")
    rms = np.sqrt(np.average(div**2, weights=v, axis=0))
    error = float(np.average(np.linalg.norm(fluctuation - target, axis=1), weights=v))
    report = dict(receipt, pairing=pairing, scaled_mean_error=mean, physical_l1=error,
                  rms=dict(zip(DIVERGENCES, rms.tolist())),
                  scaled_signed=dict(zip(DIVERGENCES, signed.tolist())))
    return field, div, report


def run(program, family, n, saved):
    check(16, check(8, None))
    audit = json.loads((HERE / f"n{n}.json").read_bytes())
    mesh, h, cov, third, fourth, _, packet, pins = geometry(n, None)
    fits, pins["support_sha256"] = supports(program, packet, n**3)
    require(audit["pins"] == pins, "original support and geometry")
    profile, control, ref, target = originals(family, n)
    samples = field_values(mesh, tuple(MONOMIALS[family]), 2)
    encoded = encode_fields(mesh, samples, BACKGROUND, cov)
    require(np.array_equal(mesh["vol"], target["volume"])
            and np.array_equal(mesh["cell"], target["centroids"])
            and sha256(encoded).hexdigest() == profile["metric_input_sha256"]
            and pins["third_sha256"] == profile["third_moment_input_sha256"],
            "original cell, polygon and sampled potential words")
    if saved is not None:
        require(saved.read_bytes() == encoded + b"M2CCUB01" + third.tobytes(), "saved input differs")
    cubic, quartic = traces(mesh, fits, h, cov, third, fourth, samples, audit["row_sha256"])
    b, d, original = observe_trace(mesh, cubic, cov, target["average"], "cubic")
    gap = float(max(abs(b-control["field"]).max(), abs(d-control["divergence"]).max())) / B_SCALE
    require(gap <= 1e-12, "cubic replay mismatch")
    _, _, candidate = observe_trace(mesh, quartic, cov, target["average"], "quartic")
    return dict(n=n, family=family, native_sha256=sha("curl-profiles"), weights=audit["row_sha256"],
                packet=profile["metric_input_sha256"], cubic_native=profile["native_sha256"],
                reference=ref["observations_sha256"], reference_uncertainty=ref["reference_uncertainty"],
                scaled_control_gap=gap, cubic=original, quartic=candidate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("support", type=Path)
    parser.add_argument("profiles", type=Path)
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("output", type=Path, help="new directory for this case")
    parser.add_argument("--saved", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    program, binary = args.support.resolve(strict=True), args.profiles.resolve(strict=True)
    inputs = args.saved.resolve(strict=True) if args.saved else None
    os.chdir(args.output)
    Path("curl-profiles").symlink_to(binary)
    result = run(program, args.family, args.n, inputs)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
