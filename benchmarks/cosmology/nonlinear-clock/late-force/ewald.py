#!/usr/bin/env python3
"""Independent, softened periodic acceleration on the pinned late C1 snapshot."""

import argparse
import hashlib
import io
from itertools import product
import json
import math
from pathlib import Path

import numpy as np
from scipy.special import erfc, gammainc


SOURCE = "01031636248e545b2330f3f7577eba82bfafeb94d5177d6a84e64066587cad5c"
PARTICLES = 64 ** 3
BOX = 100.
G = 43.0187083681447
EPSILON = 0.01
RADIUS = 2.8 * EPSILON
SPLITS = {4: 9, 6: 13}
TARGETS = 19 + 4021 * np.arange(64, dtype=np.int64)


def tail_bound(alpha, modes):
    """Omitted image and Fourier shells in units of G M / L², as in 3dc41ea718."""
    real_first = (400 / 9 / math.sqrt(math.pi)) * (2 / (3 * alpha) + 4 * alpha)
    real_first *= math.exp(-(1.5 * alpha) ** 2)
    real = real_first / (1 - 1.5 * math.exp(-4 * alpha ** 2))
    k = (math.pi / alpha) ** 2
    n = modes + 1
    fourier_first = 50 * n * math.exp(-k * n ** 2)
    fourier = fourier_first / (1 - 1.5 * math.exp(-k * (2 * n + 1)))
    return real + fourier


def enclosed_spline(u):
    """Mass of the unit cubic spline inside fractional radius u."""
    return np.where(u >= 1., 1., np.where(
        u < 0.5,
        u ** 3 * (32 / 3 + u ** 2 * (32 * u - 192 / 5)),
        u ** 3 * (64 / 3 - 48 * u + u ** 2 * (192 / 5 - 32 * u / 3)) - 1 / 15))


def real_force(x, weight, targets, alpha, radius):
    force = np.zeros((len(targets), 3))
    nearest = np.empty(len(targets))
    counts = np.zeros(len(targets), dtype=np.int64)
    for row, i in enumerate(targets):
        separation = x[i] - x
        separation -= np.rint(separation)
        for image in product((-1, 0, 1), repeat=3):
            displacement = separation + image
            r = np.sqrt(np.einsum("ij,ij->i", displacement, displacement))
            central = image == (0, 0, 0)
            if central:
                r[i] = math.inf
                nearest[row] = r.min()
                if not 0 < nearest[row] < math.inf:
                    raise ValueError("coincident or missing non-self source")
                inside = r < radius
                counts[row] = np.count_nonzero(inside)
                r[i] = 1.
            z = alpha * r
            enclosed = erfc(z) + (2 / math.sqrt(math.pi)) * z * np.exp(-z ** 2)
            if central:
                enclosed[i] = 0.
                if counts[row]:
                    # Replace Newton by the compact spline before summation.
                    # P(3/2,z²) is the enclosed Ewald Gaussian mass. This
                    # avoids subtracting two nearly equal inverse-square terms.
                    enclosed[inside] = (enclosed_spline(r[inside] / radius)
                                        - gammainc(1.5, z[inside] ** 2))
            coeff = weight * enclosed / r ** 3
            force[row] -= np.sum(displacement * coeff[:, None], axis=0)
    return force, nearest, counts


def reciprocal_force(x, weight, targets, alpha, modes, block=4096):
    """Direct mode sum. Factor each source phase by axis to reuse exponentials."""
    axis = np.arange(-modes, modes + 1)
    pairs = np.array([(i, j) for i in range(modes + 1) for j in axis
                      if i > 0 or j >= 0], dtype=np.int64)
    mass = np.zeros((len(pairs), len(axis)), dtype=np.complex128)
    for start in range(0, len(x), block):
        end = start + block
        phases = np.exp((-1j * math.tau) * x[start:end, :, None] * axis)
        xy = phases[:, 0, modes + pairs[:, 0]] * phases[:, 1, modes + pairs[:, 1]]
        xy *= weight[start:end, None]
        mass += xy.T @ phases[:, 2, :]  # Plain transpose, not a complex adjoint.
    # Retain exactly one vector of each ± pair. Only (0,0,k) needs trimming.
    vectors = np.column_stack((np.repeat(pairs, len(axis), axis=0), np.tile(axis, len(pairs))))
    keep = (vectors[:, 0] > 0) | (vectors[:, 1] > 0) | (vectors[:, 2] > 0)
    k = math.tau * vectors[keep]
    k2 = np.einsum("ij,ij->i", k, k)
    kernel = (-8 * math.pi) * np.exp(-k2 / (4 * alpha ** 2)) / k2
    response = (np.exp(1j * (x[targets] @ k.T)) * mass.ravel()[keep]).imag
    return response @ (kernel[:, None] * k)


def ewald(x, weight, targets, alpha, modes, radius=0.):
    """Coordinates and spline radius in box lengths, masses in total mass units."""
    if (x.shape != (len(weight), 3) or weight.ndim != 1
            or not np.isfinite(x).all() or np.any(x < 0) or np.any(x >= 1)
            or np.any(weight <= 0) or not np.isfinite(weight).all()
            or abs(math.fsum(weight) - 1.) > 1e-12
            or targets.ndim != 1 or not len(targets) or targets.dtype.kind not in "iu"
            or np.any(targets < 0) or np.any(targets >= len(x)) or np.any(targets[1:] <= targets[:-1])
            or not 0 <= radius < 0.5 or SPLITS.get(alpha) != modes):
        raise ValueError("invalid normalized Ewald catalogue, targets, radius or split")
    real, nearest, counts = real_force(x, weight, targets, alpha, radius)
    force = real + reciprocal_force(x, weight, targets, alpha, modes)
    if not np.isfinite(force).all():
        raise ValueError("nonfinite Ewald acceleration")
    return force, nearest, counts


def read_catalogue(path):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE:
        raise ValueError("wrong late snapshot digest")
    stream = io.BytesIO(raw)
    if stream.readline().strip() != b"id,mass,x,y,z,vx,vy,vz,qx,qy,qz":
        raise ValueError("wrong late snapshot columns")
    data = np.loadtxt(stream, delimiter=",", dtype=np.float64)
    if (data.shape != (PARTICLES, 11) or not np.isfinite(data).all()
            or not np.array_equal(data[:, 0], np.arange(1, PARTICLES + 1))
            or np.any(data[:, 1] <= 0.) or np.any(data[:, 2:5] < 0.) or np.any(data[:, 2:5] >= BOX)
            or not np.array_equal(data[:, 5:8], data[:, 8:11])):
        raise ValueError("wrong late snapshot census, positions or a=1 momenta")
    return data[:, 0].astype(np.int64), data[:, 1].copy(), data[:, 2:5].copy()


def measure(alpha):
    modes = SPLITS[alpha]
    bound = tail_bound(alpha, modes)
    if not 0 <= bound < 1e-10:
        raise ValueError("excessive omitted Ewald tail")
    ids, mass, positions = read_catalogue(Path("initial.csv"))
    total = math.fsum(mass)
    unit = G * total / BOX ** 2
    force, nearest, counts = ewald(positions / BOX, mass / total, TARGETS, alpha, modes, RADIUS / BOX)
    return dict(schema="openmhd-c1-late-ewald-v1", source_sha256=SOURCE, particles=len(ids),
                a=1., box=BOX, gravitational_constant=G, softening=EPSILON, spline_radius=RADIUS,
                split=dict(alpha_times_box=alpha, reciprocal_cube=modes),
                target_indices=TARGETS.tolist(), g_unit=unit, tail_bound_normalized=bound,
                minimum_target_distance=float(nearest.min() * BOX), overlap_count=int(counts.sum()),
                records=[dict(id=int(ids[i]), position=positions[i].tolist(),
                              force=(force[row] * unit).tolist(),
                              minimum_distance=float(nearest[row] * BOX),
                              overlap_count=int(counts[row])) for row, i in enumerate(TARGETS)])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("alpha", choices=SPLITS, type=int)
    args = parser.parse_args()
    print(json.dumps(measure(args.alpha), sort_keys=True, indent=2, allow_nan=False))
