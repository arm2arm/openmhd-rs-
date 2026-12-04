"""Direct force on selected particles in a neutralized periodic cube."""

import gzip
from itertools import product
import json
import math
from pathlib import Path
import sys

import numpy as np
from scipy.special import erfc

from review_matched_box import csv_particles, pin


def tail_bound(alpha, modes):
    """Bound omitted cubic image shells in units of G M / L²."""
    real_first = (400 / 9 / math.sqrt(math.pi)) * (2 / (3 * alpha) + 4 * alpha)
    real_first *= math.exp(-(1.5 * alpha)**2)
    real = real_first / (1 - 1.5 * math.exp(-4 * alpha**2))
    k = (math.pi / alpha)**2
    n = modes + 1
    fourier_first = 50 * n * math.exp(-k * n**2)
    fourier = fourier_first / (1 - 1.5 * math.exp(-k * (2 * n + 1)))
    return real + fourier


def real_force(x, weight, targets, alpha):
    force = np.zeros((len(targets), 3), dtype=np.float64)
    minimum = math.inf
    for row, i in enumerate(targets):
        separation = x[i] - x
        separation -= np.rint(separation)
        distances = np.einsum("ij,ij->i", separation, separation)
        distances[i] = math.inf
        minimum = min(minimum, math.sqrt(float(distances.min())))
        if minimum <= 0.0:
            raise ValueError("distinct periodic particles required")
        for image in product((-1, 0, 1), repeat=3):
            displacement = separation + image
            radius = np.sqrt(np.einsum("ij,ij->i", displacement, displacement))
            own_image = image == (0, 0, 0)
            if own_image:
                radius[i] = 1.0
            z = alpha * radius
            enclosed = erfc(z) + (2 / math.sqrt(math.pi)) * z * np.exp(-z**2)
            coeff = weight * enclosed / radius**3
            if own_image:
                coeff[i] = 0.0
            force[row] -= np.sum(displacement * coeff[:, None], axis=0)
    return force, minimum


def reciprocal_force(x, weight, targets, alpha, modes):
    vectors = math.tau * np.array(
        [n for n in product(range(-modes, modes + 1), repeat=3) if n > (0, 0, 0)]
    )
    force = np.zeros((len(targets), 3), dtype=np.float64)
    for start in range(0, len(vectors), 32):
        k = vectors[start:start + 32]
        k2 = np.einsum("ij,ij->i", k, k)
        mass = weight @ np.exp(-1j * (x @ k.T))
        target_phase = np.exp(1j * (x[targets] @ k.T))
        response = (target_phase * mass).imag
        kernel = (-8 * math.pi) * np.exp(-k2 / (4 * alpha**2)) / k2
        force += response @ (kernel[:, None] * k)
    return force


def ewald(x, weight, targets, alpha, modes):
    """Compute acceleration in units of G M / L² from positions in box units."""
    real, minimum = real_force(x, weight, targets, alpha)
    return real + reciprocal_force(x, weight, targets, alpha, modes), minimum


def measure(root):
    case = json.loads((root / "case.json").read_bytes())
    for name, identity in case["inputs"].items():
        if pin((root / name).read_bytes()) != identity:
            raise ValueError("different same-snapshot Ewald input " + name)
    imported = json.loads((root / "initial.json").read_bytes())["import"]
    raw = gzip.decompress((root / "particles.csv.gz").read_bytes())
    if pin(raw) != imported["output"] or pin(raw) != case["particle_csv"]:
        raise ValueError("different verified initial particle words")
    ids, mass, x = csv_particles(raw)
    box = imported["header"]["box_length"]
    gravitational_constant = imported["header"]["gravitational_constant"]
    targets = np.asarray(case["target_indices"], dtype=np.int64)
    if (len(ids) != case["particles"] or np.any(ids[1:] <= ids[:-1])
            or not np.isfinite(mass).all() or np.any(mass <= 0.)
            or not np.isfinite(x).all() or np.any(x < 0.) or np.any(x >= box)
            or not len(targets) or np.any(targets < 0) or np.any(targets >= len(ids))
            or np.any(targets[1:] <= targets[:-1])):
        raise ValueError("invalid sorted masses, periodic positions or targets")
    total = math.fsum(mass)
    normalization = gravitational_constant * total / box**2
    split = case["split"]
    alpha, modes = split["alpha_times_box"], split["reciprocal_cube"]
    tail = tail_bound(alpha, modes)
    if tail > case["tail_limit"]:
        raise ValueError("Ewald truncation bound exceeds the registered limit")
    g, minimum = ewald(x / box, mass / total, targets, alpha, modes)
    if not np.isfinite(g).all():
        raise ValueError("nonfinite Ewald force")
    return dict(schema="openmhd-c1-ewald-force-v1", case=case, tail_bound_normalized=tail,
                g_unit=normalization, minimum_target_distance=minimum * box,
                records=[dict(id=int(ids[i]), position=x[i].tolist(), force=(g[row] * normalization).tolist())
                         for row, i in enumerate(targets)])


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    verdict = measure(root)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(verdict, stream, indent=2, allow_nan=False)
        stream.write("\n")
