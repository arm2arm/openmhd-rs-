"""Measure the arithmetic-face divergence of the analytic samples themselves."""
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from m2b_o02 import face_divergence, norms
from m2c_localized_refinement import B_SCALE, field_values, get_geometry
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments


def main():
    job = json.loads(Path("case.json").read_bytes())
    for name, pin in job["inputs"].items():
        if sha(name) != pin:
            raise ValueError("changed original reference input " + name)
    sampling = job["sampling"]
    if sampling not in ("point", "average"):
        raise ValueError("invalid analytic magnetic reference sampling")
    selected = job["reference_case"]
    mesh, vertices, groups = get_geometry(selected)
    covariance = np.empty((len(mesh["area"]), 3, 3))
    for ix, _, _, _, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
    values = field_values(mesh, tuple(selected["exponents"]), selected["component"])
    encoded = encode_fields(mesh, values, selected["mean"], covariance)
    if sha256(encoded).hexdigest() != job["metric_input_sha256"]:
        raise ValueError("same original geometry and potential words required")
    with np.load("reference.npz", allow_pickle=False) as raw:
        if not (np.array_equal(mesh["vol"], raw["volume"])
                and np.array_equal(mesh["cell"], raw["centroids"])):
            raise ValueError("original geometry and reference arrays differ")
        magnetic = raw[sampling]
    if magnetic.shape != mesh["cell"].shape or not np.isfinite(magnetic).all():
        raise ValueError("invalid exact magnetic samples")
    div = face_divergence(mesh, magnetic + selected["mean"])
    diagnostic = norms(div, mesh["vol"])
    np.save("arithmetic.npy", div, allow_pickle=False)
    report = dict(schema="openmhd.m2c.exact-localized-arithmetic-face-divergence.v1",
                  case=job, divergence=diagnostic, signed_budget=abs(diagnostic["signed_mean"])/B_SCALE,
                  raw_sha256=sha("arithmetic.npy"))
    Path("result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
