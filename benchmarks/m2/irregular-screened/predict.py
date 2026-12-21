"""Predict the missing magnetic variation from omitted potential samples."""

import argparse
from hashlib import sha256
from itertools import combinations_with_replacement
import json
import os
from pathlib import Path
import subprocess

import numpy as np
from scipy.spatial import cKDTree

from m2b_periodic_geometry import irregular_with_ridges
from m2c_localized_refinement import BACKGROUND, field_values, third_polygon_moments
from m2c_reduce_localized_refinement import MONOMIALS, require
from m2c_shared_face_map import sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions


TERMS = [p for d in range(4) for p in combinations_with_replacement(range(3), d)]


def weights(offset):
    """Evaluation at the omitted origin in a dimensionless periodic chart."""
    squared = np.sum(offset**2, axis=1)
    require(len(squared) > len(TERMS) and np.all((0. < squared) & (squared < 2.5**2)),
            "distinct interior neighbours without the centre")
    w = (1.-squared/2.5**2)**2
    x = np.column_stack([np.prod(offset[:, p], axis=1) for p in TERMS])
    unit = np.zeros(len(TERMS))
    unit[0] = 1.
    dual, _, rank, singular = np.linalg.lstsq((w[:, None]*x).T, unit, rcond=None)
    row = dual*w
    defect = float(max(abs(row@x-unit)))
    require(rank == len(unit) and defect <= 1.e-12, "cubic reproduction")
    return row, defect, float(singular[0]/singular[-1])


def withheld(centers, volume, sampled):
    require(sampled.shape == centers.shape == (len(volume), 3) and np.isfinite(sampled).all()
            and np.all(volume > 0) and np.all(sampled[:, :2] == 0.), "axial samples")
    h = np.cbrt(volume)
    require(max(2.5*h) < .5, "unique periodic image in the compact stencil")
    tree = cKDTree(centers % 1., boxsize=1.)
    near = tree.query_ball_point(centers % 1., 2.5*h+1.e-12, return_sorted=True)
    predicted = np.zeros_like(sampled)
    defects, conditions, sizes = [], [], []
    for i, ids in enumerate(near):
        peers = np.asarray([j for j in ids if j != i], dtype=int)
        delta = centers[peers]-centers[i]
        chart = (delta-np.rint(delta))/h[i]
        distance = np.linalg.norm(chart, axis=1)
        require(np.all(abs(distance-2.5) > 1.e-12), "ambiguous metric boundary")
        keep = distance < 2.5
        row, defect, condition = weights(chart[keep])
        values = sampled[peers[keep], 2]
        predicted[i, 2] = values[0] + row @ (values-values[0])
        defects.append(defect)
        conditions.append(condition)
        sizes.append(len(values))
    return predicted, dict(smallest=min(sizes), largest=max(sizes), defect=max(defects),
                           condition=max(conditions))


def run(program, family, n):
    sites = positions(n, "seed1")
    mesh, vertices, groups = irregular_with_ridges(n, sites)
    sampled = field_values(mesh, tuple(MONOMIALS[family]), 2)
    predicted, control = withheld(mesh["cell"], mesh["vol"], sampled)
    covariance = np.empty((len(mesh["area"]), 3, 3))
    third = np.empty((len(covariance), 10))
    for ix, d, e, w, cov in polygon_moments(mesh, ordered_polygons(mesh, vertices, groups)):
        covariance[ix] = cov
        third[ix] = third_polygon_moments(d, e, w, mesh["normal"][ix])
    extension = b"M2CCUB01" + third.astype("<f8").tobytes()
    original = encode_fields(mesh, sampled, BACKGROUND, covariance)
    packet = encode_fields(mesh, sampled-predicted, [0.]*3, covariance)
    Path("residual.bin").write_bytes(packet + extension)
    subprocess.run([str(program), "residual.bin", "prediction.bin", "1",
                    "shared", "cubic-compact-metric"], check=True, timeout=300)
    return dict(n=n, family=family, binary_sha256=sha(program), controls=control,
                generator_sha256=sha256(sites.astype("<f8").tobytes()).hexdigest(),
                metric_input_sha256=sha256(original).hexdigest(),
                third_moment_input_sha256=sha256(extension).hexdigest(),
                residual_sha256=sha256(packet).hexdigest(), output_sha256=sha("prediction.bin"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("family", choices=MONOMIALS)
    parser.add_argument("n", type=int, choices=(8, 16))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    binary = args.program.resolve(strict=True)
    args.output.mkdir()
    os.chdir(args.output)
    result = run(binary, args.family, args.n)
    Path("result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
