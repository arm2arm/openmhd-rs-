"""Attribute arithmetic-face divergence on matched localized curl samples."""

from hashlib import sha256
import io
import json
from pathlib import Path
import sys

import numpy as np

from m2b_o02 import face_divergence, norms
from m2c_localized_refinement import B_SCALE, field_values, get_geometry
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


OPERATORS = {"point": "point", "shared": "average"}
SUPPORTS = ("metric", "compact-metric")
ARRAY_LIMIT = 1e-12


def attribution(volume, reference, fitted, error):
    """Keep the signed interaction in the squared volume-weighted RMS."""
    n = len(volume)
    if n == 0 or volume.shape != (n,) or np.any(volume <= 0) or not np.isfinite(volume).all():
        raise ValueError("invalid cell volumes")
    if any(v.shape != (n,) or not np.isfinite(v).all() for v in (reference, fitted, error)):
        raise ValueError("invalid divergence arrays")
    defect = float(np.max(np.abs(fitted - reference - error))) / B_SCALE
    if defect > ARRAY_LIMIT:
        raise ValueError("face-divergence linearity defect")
    exact_rms = norms(reference, volume)["rms"]
    fitted_rms = norms(fitted, volume)["rms"]
    error_rms = norms(error, volume)["rms"]
    cross = float(2 * np.average(reference * error, weights=volume))
    energies = (exact_rms**2, fitted_rms**2, error_rms**2)
    balance = abs(energies[1] - (energies[0] + energies[2] + cross))
    return dict(reference_rms=exact_rms, fitted_rms=fitted_rms, reconstruction_rms=error_rms,
                twice_inner_product=cross, energy_balance=balance,
                scaled_maximum_linearity_defect=defect)


def load_array(path, pin):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != pin:
        raise ValueError("changed frozen observation " + path.name)
    return np.load(io.BytesIO(raw), allow_pickle=False)


def max_scaled_difference(expected, actual):
    if actual.shape != expected.shape or not np.isfinite(actual).all():
        raise ValueError("invalid retained arithmetic-face samples")
    return float(np.max(np.abs(expected - actual))) / B_SCALE


def main(directory, output):
    root = Path(directory)
    plan = json.loads((root / "selection.json").read_bytes())
    case = plan["reference_case"]
    exponents = tuple(case["exponents"])
    if exponents not in ((1, 1, 0), (1, 1, 1)) or case["component"] != 2 or case["mesh"] != "seed1":
        raise ValueError("unregistered localized reference")
    if set(plan["profiles"]) != {f"{key}-{support}" for key in OPERATORS for support in SUPPORTS}:
        raise ValueError("require the complete matched metric comparison")
    mesh, vertices, groups = get_geometry(case)
    volume = mesh["vol"]
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for indices, _, _, _, moments in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[indices] = moments
    values = field_values(mesh, exponents, case["component"])
    data = encode_fields(mesh, values, case["mean"], covariance)
    if sha256(data).hexdigest() != plan["metric_input_sha256"]:
        raise ValueError("different original metric words")
    samples = {}
    with load_array(root / "reference.npz", plan["reference_array"]) as array:
        if not (np.array_equal(volume, array["volume"]) and np.array_equal(mesh["cell"], array["centroids"])):
            raise ValueError("original geometry and reference arrays differ")
        for sampling in OPERATORS.values():
            samples[sampling] = array[sampling] + case["mean"]
    raw, records = {}, {}
    for op, sampling in OPERATORS.items():
        exact_field = samples[sampling]
        if exact_field.shape != mesh["cell"].shape or not np.isfinite(exact_field).all():
            raise ValueError("invalid reference curl samples")
        exact = face_divergence(mesh, exact_field)
        analytic = plan["analytic_face"][sampling]
        archived_exact = load_array(root / f"{sampling}.npy", analytic["sha256"])
        ref_gap = max_scaled_difference(exact, archived_exact)
        if ref_gap > ARRAY_LIMIT:
            raise ValueError("arithmetic-face reference does not match the retained diagnostic")
        raw[f"{op}-reference"] = exact
        for support in SUPPORTS:
            key = f"{op}-{support}"
            pin = plan["profiles"][key]["sha256"]
            with load_array(root / f"{key}.npz", pin) as array:
                field, native = array["field"], array["arithmetic_face_divergence"]
                if not np.array_equal(volume, array["volume"]):
                    raise ValueError("different original fitted cell volumes")
            if field.shape != exact_field.shape or not np.isfinite(field).all():
                raise ValueError("invalid fitted curl samples")
            fitted = face_divergence(mesh, field)
            error = face_divergence(mesh, field - exact_field)
            gap = max_scaled_difference(fitted, native)
            if gap > ARRAY_LIMIT:
                raise ValueError("arithmetic-face reconstruction does not match the retained diagnostic")
            records[key] = dict(attribution(volume, exact, fitted, error),
                                scaled_archived_reference_gap=ref_gap, scaled_archived_profile_gap=gap)
            raw[f"{key}-fitted"], raw[f"{key}-error"] = fitted, error
    np.savez_compressed("attribution.npz", volume=volume, **raw)
    report = dict(schema="openmhd.m2c.localized-divergence-attribution.v1", plan=plan, records=records,
                  arrays_sha256=sha256(Path("attribution.npz").read_bytes()).hexdigest(),
                  whole_cf_space=False)
    with Path(output).open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
