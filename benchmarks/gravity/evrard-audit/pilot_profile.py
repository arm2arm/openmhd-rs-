#!/usr/bin/env python3
"""Measure the spatial representation of the archived 100-cell REANA pilot."""

import gzip
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ARCHIVE = ROOT / "tests/reference/evrard_pilot/stdout.txt.gz"
SHA = "b89b4a0437f7f58b6958de3697a2585e3d86e6ab59c048ed8ccb0c48c53bc69a"
BOX, CORE, AMBIENT = 4.0, 0.05, 0.0001


def read_states():
    raw = gzip.decompress(ARCHIVE.read_bytes())
    if hashlib.sha256(raw).hexdigest() != SHA:
        raise ValueError("Unexpected pilot archive")
    rows = [line.split()[1:] for line in raw.splitlines() if line.startswith(b"cell ")]
    frames = np.asarray(rows, dtype=float).reshape(9, 100, 19)
    if not np.all(frames[:, :, 0] == np.arange(100)):
        raise ValueError("Unexpected owner order")
    np.testing.assert_allclose(frames[:, :, 11].sum(axis=1), BOX**3, rtol=1e-12)
    np.testing.assert_allclose(frames[:, :, 11] * frames[:, :, 13], frames[:, :, 12], rtol=1e-12)
    return frames


def target(r):
    """Normalized integral of the pilot cloud 1/max(r, CORE) cut at R=1."""
    inside = min(r, CORE)
    outer = min(r, 1.0)
    return (inside**3 / (3 * CORE) + (outer**2 - inside**2) / 2) / (0.5 - CORE**2 / 6)


def midpoint(tree, density, n):
    """Integrate inside R on a Cartesian lattice, independently of sphere sampling."""
    u = (np.arange(n) + 0.5) * 2 / n - 1
    x, y = np.meshgrid(u, u)
    mass = 0.0
    for z in u:
        keep = x*x + y*y + z*z <= 1
        xyz = np.column_stack((x[keep], y[keep], np.full(keep.sum(), z)))
        mass += density[tree.query(BOX / 2 + xyz)[1]].sum()
    return float(mass * (2 / n)**3)


def sphere():
    """Equal-volume points in a unit ball, deterministic Sobol sequence."""
    from scipy.stats import qmc

    u, v, w = qmc.Sobol(d=3, scramble=False).random_base2(20).T
    z = 2*v - 1
    s = np.sqrt(1 - z*z)
    return np.cbrt(u[:, None]) * np.column_stack((s*np.cos(2*np.pi*w), s*np.sin(2*np.pi*w), z))


def measure():
    from scipy.spatial import cKDTree

    frames = read_states()
    initial = frames[0]
    tree = cKDTree(initial[:, 5:8], boxsize=BOX)
    density = initial[:, 13] - AMBIENT
    mass = initial[:, 12] - AMBIENT * initial[:, 11]
    np.testing.assert_allclose(mass.sum(), 1, atol=1e-12, rtol=0)
    radii = np.linalg.norm(initial[:, 8:11] - BOX / 2, axis=1)
    points = sphere()
    profile = []
    for r in (0.05, 0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5):
        owner = tree.query(BOX / 2 + points * r)[1]
        profile.append(dict(
            radius=r,
            capped_target=target(r),
            cell_averages=float(density[owner].mean() * 4*np.pi*r**3/3),
            centroid_sources_before_cic=float(mass[radii <= r].sum()),
            centroids_inside=int(np.count_nonzero(radii <= r)),
        ))
    delta = frames[:, :, 5:8] - initial[:, 5:8]
    delta -= BOX * np.rint(delta / BOX)
    return dict(
        source_sha256=SHA,
        archived_time_range=[0, 0.2],
        max_sampled_generator_displacement=float(np.linalg.norm(delta, axis=2).max()),
        total_initial_cloud_mass=float(mass.sum()),
        mass_inside_one_midpoint={str(n): midpoint(tree, density, n) for n in (96, 192)},
        initial_mass_profile_sobol_2pow20=profile,
    )


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2, allow_nan=False))
