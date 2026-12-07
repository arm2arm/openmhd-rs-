"""Recheck exact quadratic reproduction where a complete stencil lies on the plateau."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from m2c_localized_refinement import B_SCALE, field_values, get_geometry
from m2c_polynomial_reference import EPS, PLATEAU, SUPPORT
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


MARGIN = 256 * EPS
ERROR_LIMIT = 1e-10


def close_neighbours(mesh, cells):
    left, right = mesh["left"], mesh["right"]
    edge = cells[left] & cells[right] & np.all(mesh["image"] == 0, axis=1)
    result = cells.copy()
    np.logical_and.at(result, left, edge)
    np.logical_and.at(result, right, edge)
    return result


def supports_in_plateau(mesh, radius):
    distances = np.linalg.norm(mesh["cell"] - 0.5, axis=1)
    if radius is not None:
        # The whole support ball is inside the same copy of the plateau.
        return distances + radius * np.cbrt(mesh["vol"]) <= PLATEAU - MARGIN
    result = distances <= PLATEAU - MARGIN
    # Cover the full three rings. This includes the two-ring fit and its
    # prescribed rank fallback without assuming which branch each owner used.
    for _ in range(3):
        result = close_neighbours(mesh, result)
    return result


def main(directory, output):
    root, output = Path(directory), Path(output)
    plan = json.loads((root / "selection.json").read_bytes())
    selection = plan["reference_case"]
    if selection["exponents"] != [1, 1, 0] or selection["component"] != 2:
        raise ValueError("the plateau comparison uses the registered quadratic xy potential")
    mesh, vertices, groups = get_geometry(selection)
    covariance = np.empty((len(mesh["area"]), 3, 3))
    closed_cells = np.ones(len(mesh["vol"]), dtype=bool)
    polygons = ordered_polygons(mesh, vertices, groups)
    for indices, unrolled, _, _, moments in polygon_moments(mesh, polygons):
        covariance[indices] = moments
        polygon = mesh["face"][indices, None, :] + unrolled
        inside = np.all(np.linalg.norm(polygon - 0.5, axis=2) <= PLATEAU - MARGIN, axis=1)
        inside &= np.all(mesh["image"][indices] == 0, axis=1)
        for side in ("left", "right"):
            np.logical_and.at(closed_cells, mesh[side][indices], inside)
    a = field_values(mesh, (1, 1, 0), 2)
    if sha256(encode_fields(mesh, a, selection["mean"], covariance)).hexdigest() != plan["metric_input_sha256"]:
        raise ValueError("different original metric words")
    # Inside the plateau curl(0,0,xy/R^2) is affine. Its volume average
    # equals its value at the actual volume centroid.
    xy = (mesh["cell"][:, :2] - 0.5) / SUPPORT**2
    exact = np.column_stack((xy[:, 0], -xy[:, 1], np.zeros(len(xy)))) + selection["mean"]
    radius = {"rings": None, "metric": 4., "compact-metric": 2.5}
    records, raw = {}, {}
    for label, item in plan["profiles"].items():
        operator, support = item["operator"], item["support"]
        eligible = supports_in_plateau(mesh, radius[support])
        if operator == "shared":
            eligible = close_neighbours(mesh, eligible) & closed_cells
        elif operator != "point":
            raise ValueError("invalid plateau comparison operator")
        observation = root / (label + ".npz")
        if sha256(observation.read_bytes()).hexdigest() != item["observation_sha256"]:
            raise ValueError("changed original profile arrays")
        with np.load(observation, allow_pickle=False) as arrays:
            field = arrays["field"]
            if not np.array_equal(arrays["volume"], mesh["vol"]) or field.shape != exact.shape:
                raise ValueError("the original profile has different cell data")
        selected = np.flatnonzero(eligible)
        error = np.linalg.norm(field[selected] - exact[selected], axis=1)/B_SCALE
        raw[label+"-owners"], raw[label+"-errors"] = selected, error
        largest = float(np.max(error)) if len(selected) else None
        status = "empty" if largest is None else "passed" if largest <= ERROR_LIMIT else "failed"
        records[label] = dict(eligible=len(selected), maximum_scaled_error=largest, status=status)
    np.savez_compressed("plateau.npz", **raw)
    report = dict(schema="openmhd.m2c.localized-quadratic-plateau.v1", plan=plan,
                  exact_reproduction_limit=ERROR_LIMIT, records=records,
                  arrays_sha256=sha256(Path("plateau.npz").read_bytes()).hexdigest())
    with output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
