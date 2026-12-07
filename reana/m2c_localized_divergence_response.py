"""Reproduce the three existing divergence diagnostics on pinned analytic fields."""

import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess

import numpy as np

from m2b_o02 import face_divergence, norms
from m2c_localized_refinement import B_SCALE, field_values, get_geometry
from m2c_shared_face_map import Stream, sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


OPERATORS = ("cell_ls", "face_mean", "face_limited")
CANCEL_LIMIT = 1e-12


def response(reference, perturbed, expected, volume):
    observed = perturbed - reference
    expected_rms = float(np.sqrt(np.average(expected**2, weights=volume)))
    measured_rms = float(np.sqrt(np.average(observed**2, weights=volume)))
    if expected_rms <= 0 or not np.isfinite(expected_rms) or not np.isfinite(measured_rms):
        raise ValueError("invalid calibration mode or response")
    inner = float(np.average(expected * observed, weights=volume))
    gain = inner / expected_rms**2
    correlation = inner / (measured_rms * expected_rms) if measured_rms else 0.
    return dict(gain=gain, correlation=correlation, rms=measured_rms,
                passed=0.5 <= gain <= 1.5 and correlation >= 0.75)


def observe(mesh, covariance, selection, field, tag):
    inputs = Path(tag + "-input.bin")
    outputs = Path(tag + "-native.bin")
    inputs.write_bytes(encode_fields(mesh, field, selection["mean"], covariance))
    command = [str(Path("curl-profiles").resolve()), str(inputs), str(outputs), str(selection["threads"]),
               "field", "external"]
    run = subprocess.run(command, capture_output=True, timeout=600)
    Path(tag + "-stderr.txt").write_bytes(run.stderr)
    run.check_returncode()
    stream = Stream(outputs)
    n = len(mesh["vol"])
    if (stream.label(), stream.label(), stream.label(), stream.count()) != (
            "periodic-external-field-divergence-v1", "external", "delivered-b-v1", n):
        raise ValueError("unexpected external-field observation")
    values = stream.array(n*6).reshape(n, 6)
    if stream.reader.read(1) or not np.isfinite(values).all() or values[:, :3].tobytes() != field.astype("<f8").tobytes():
        raise ValueError("external field words or divergence output differ")
    independent = face_divergence(mesh, field)
    gap = float(np.max(abs(independent - values[:, 4])))/B_SCALE
    if gap > CANCEL_LIMIT:
        raise ValueError("independent face divergence disagrees")
    return values[:, 3:], independent, dict(input=sha(inputs), output=sha(outputs), gap=gap)


def main():
    job = json.loads(Path("case.json").read_bytes())
    for name, pin in job["inputs"].items():
        if sha(name) != pin:
            raise ValueError("changed original input " + name)
    sampling, selection = job["sampling"], job["reference_case"]
    if sampling not in ("point", "average"):
        raise ValueError("invalid analytic sampling")
    mesh, vertices, groups = get_geometry(selection)
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
    potential = field_values(mesh, tuple(selection["exponents"]), selection["component"])
    original = encode_fields(mesh, potential, selection["mean"], covariance)
    if sha256(original).hexdigest() != job["metric_input_sha256"]:
        raise ValueError("different original metric words")
    with np.load("reference.npz", allow_pickle=False) as arrays:
        if not (np.array_equal(mesh["vol"], arrays["volume"]) and np.array_equal(mesh["cell"], arrays["centroids"])):
            raise ValueError("different original geometry or sample order")
        base = arrays[sampling] + selection["mean"]
    if base.shape != mesh["cell"].shape or not np.isfinite(base).all():
        raise ValueError("nonfinite reference field")
    program = gzip.decompress(Path("native.gz").read_bytes())
    if sha256(program).hexdigest() != job["binary_sha256"]:
        raise ValueError("incorrect external-field executable")
    Path("curl-profiles").write_bytes(program)
    Path("curl-profiles").chmod(0o700)

    phase = 2*np.pi*mesh["cell"][:, 0]
    amplitude = B_SCALE/4
    values = amplitude*np.sin(phase)
    volume = mesh["vol"]
    added = values - np.average(values, weights=volume)
    expected = 2*np.pi*amplitude*np.cos(phase)
    injected = base.copy()
    injected[:, 0] += added
    analytic, independent, original_row = observe(mesh, covariance, selection, base, "analytic")
    perturbed, _, injection_row = observe(mesh, covariance, selection, injected, "perturbed")
    previous_arithmetic = "arithmetic.npy" in job["inputs"]
    if previous_arithmetic:
        archived = np.load("arithmetic.npy", allow_pickle=False)
        if independent.shape != archived.shape or independent.tobytes() != archived.tobytes():
            raise ValueError("analytic arithmetic-face array differs from the original run")
    elif selection["n"] != 64:
        raise ValueError("missing preceding arithmetic-face reference")

    measurements = {}
    for j, name in enumerate(OPERATORS):
        measurements[name] = dict(analytic=norms(analytic[:, j], volume),
                                  perturbation=response(analytic[:, j], perturbed[:, j], expected, volume))
    np.savez_compressed("observations.npz", volume=volume, analytic=analytic, perturbed=perturbed,
                        expected=expected, increment=added, arithmetic=independent)
    report = dict(schema="openmhd.m2c.localized-divergence-response.v1", case=job, observations=measurements,
                  original=original_row, injected=injection_row, cells=len(volume), amplitude=amplitude,
                  arrays_sha256=sha("observations.npz"),
                  sensitivity_passed=all(row["perturbation"]["passed"] for row in measurements.values()),
                  whole_cf_space=False)
    if not previous_arithmetic:
        report["arithmetic_recomputed_on_fine_grid"] = True
    with Path("result.json").open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
