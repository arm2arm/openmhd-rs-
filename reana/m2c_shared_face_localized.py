"""One fixed-geometry CF-SPACE localized-field measurement."""

import json
import math
from pathlib import Path

import numpy as np

from m2b_o02 import face_divergence, norms
from m2b_periodic_geometry import irregular_with_ridges
from m2c_polynomial_reference import EPS, SUPPORT, potential, triangle_averages
from m2c_shared_face_map import native, sha
from m2c_shared_face_spatial import encode_fields, ordered_polygons, polygon_moments, positions


def cell_reference(mesh, vertices, groups, exponents, component=2):
    """Integrate one analytic potential component on the actual polygons."""
    axis = np.eye(3)[component]
    nf = len(mesh["area"])
    count = len(mesh["vol"])
    covariance = np.empty((nf, 3, 3))
    curl = np.zeros((count, 3))
    bound = np.zeros(count)
    area = np.zeros(count)
    largest_fan = 0
    profile = ordered_polygons(mesh, vertices, groups)
    for indices, d, e, weights, moments in polygon_moments(mesh, profile):
        covariance[indices] = moments
        triangles = mesh["face"][indices, None, None, :] + np.stack((np.zeros_like(d), d, e), axis=2)
        triangles = triangles.reshape(-1, 3, 3)
        means, errors = np.empty(len(triangles)), np.empty(len(triangles))
        for start in range(0, len(triangles), 24):
            end = start + 24
            means[start:end], errors[start:end], visits = triangle_averages(triangles[start:end], exponents)
            largest_fan = max(largest_fan, int(visits.max()))
        face_integral = np.einsum("ij,ij->i", weights, means.reshape(weights.shape))
        face_bound = np.einsum("ij,ij->i", weights, errors.reshape(weights.shape))
        face_curl = np.cross(mesh["normal"][indices], axis) * face_integral[:, None]
        for owners, sign in ((mesh["left"][indices], 1), (mesh["right"][indices], -1)):
            np.add.at(curl, owners, sign * face_curl)
            np.add.at(bound, owners, face_bound)
            np.add.at(area, owners, mesh["area"][indices])
    # Include accumulation, polygon-to-fan area and floating-point volume
    # division in the allowance for the imported clipped geometry.
    bound += 4096 * EPS * area
    return covariance, curl / mesh["vol"][:, None], bound / mesh["vol"], largest_fan


def main():
    selection = json.loads(Path("selection.json").read_bytes())
    n, family = selection["n"], selection["mesh"]
    powers = tuple(selection["exponents"])
    if n != 8 or family != "seed1" or powers not in ((1, 1, 0), (1, 1, 1)):
        raise ValueError("the pilot covers two localized monomials on the same jittered 8³ mesh")
    if selection["threads"] != 2 or selection["mean"] != [0.3, -0.2, 0.4]:
        raise ValueError("unexpected pilot resources or imposed mean")
    generators = positions(n, family)
    mesh, vertices, groups = irregular_with_ridges(n, generators)
    covariance, reference, uncertainty, largest = cell_reference(mesh, vertices, groups, powers)
    mean = np.array(selection["mean"])
    a = np.zeros((len(generators), 3))
    a[:, 2] = potential(mesh["cell"], powers)
    reader = native(selection, encode_fields(mesh, a, mean, covariance))
    if reader.count() != len(generators):
        raise ValueError("native owner count")
    rows = reader.array(len(generators)*6).reshape(-1, 6)
    if reader.reader.read(1) or not np.isfinite(rows).all():
        raise ValueError("invalid native field")
    field, volume = rows[:, :3], mesh["vol"]
    scale = 1 / SUPPORT
    total_volume = math.fsum(volume)
    mean_error = np.array([
        math.fsum(v*x for v, x in zip(volume, field[:, i]))/total_volume - mean[i] for i in range(3)
    ])
    relative_l1 = float(
        np.average(np.linalg.norm(field - mean - reference, axis=1), weights=volume)
        / np.average(np.linalg.norm(reference, axis=1), weights=volume)
    )
    divergence = {name: norms(rows[:, i], volume) for i, name in enumerate(
        ("cell_ls", "face_mean", "face_limited"), 3
    )}
    independent = face_divergence(mesh, field)
    divergence_gap = float(np.max(np.abs(independent - rows[:, 4])))
    checks = {
        "reference_uncertainty": float(uncertainty.max())/scale,
        "magnetic_mean": float(max(abs(mean_error)))/scale,
        "signed_shared_face_sum": abs(divergence["face_mean"]["signed_mean"])/scale,
        "independent_face_divergence_difference": divergence_gap/scale,
    }
    limits = dict(reference_uncertainty=1e-5, magnetic_mean=1e-9,
                  signed_shared_face_sum=1e-12, independent_face_divergence_difference=1e-12)
    np.savez_compressed("observations.npz", generators=generators, centroids=mesh["cell"],
                        volumes=volume, potential=a, reference=reference + mean,
                        uncertainty=uncertainty, field=field, divergence=rows[:, 3:],
                        arithmetic_face_divergence=independent)
    report = dict(schema="openmhd.m2c.localized-shared-face-pilot.v1", selection=selection,
                  cells=len(generators), faces=len(covariance), reference_scale=scale,
                  signed_mean_error=mean_error.tolist(), relative_l1=relative_l1,
                  divergence=divergence, largest_triangle_visits=largest,
                  limits=limits, checks=checks,
                  passed=all(checks[name] <= limit for name, limit in limits.items()),
                  input_sha256=sha("input.bin"), native_sha256=sha("native.bin"),
                  observations_sha256=sha("observations.npz"))
    Path("result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
