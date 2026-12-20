"""Change only particle lattice placement on frozen, compensated PM states."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from reference import TAU, acceleration, continuum, grid, half_modes, near
from replay import read, rms
from replay_band import potential

SHIFTS = tuple(product(range(4), repeat=3))
RULES = {"one": ((0, 0, 0),), "two": ((0, 0, 0), (2, 2, 2)),
         "eight": tuple(product((0, 2), repeat=3))}


def particle_rows(points, n, k, shift):
    """Factorized transform of the translated trilinear weights.

    shift is a displacement of the lattice in physical box coordinates.
    Each axis includes the phase of the displaced lower node, followed
    by the linear interpolation factor and one inverse CIC window.
    """
    coord = (points-shift)*n
    base = np.floor(coord)
    frac = coord-base
    rows = np.exp(1j*TAU*((base/n+shift)@k.T))
    step = np.expm1(1j*TAU*k/n)
    for axis in range(3):
        rows *= 1+frac[:, axis, None]*step[:, axis]
    return rows/np.prod(np.sinc(k/n)**2, axis=1)


def average(cache, offset, rule):
    shifts = RULES[rule]
    keys = [tuple((a+b) % 4 for a, b in zip(offset, s, strict=True)) for s in shifts]
    return sum(cache[key] for key in keys)/len(keys)


def fields(k, coeff, mass, cells):
    force = acceleration(k, coeff, mass, cells)[2]
    u, diagonal, phi = potential(k, coeff, mass, cells)
    binding = u-diagonal
    near(mass@phi, 2*binding, "mass derivative")
    return force, binding


def run_band(k, exact, gas, points, side, mass):
    cells = len(mass)-len(points)
    target, energy = fields(k, exact, mass, cells)
    cache = {s: particle_rows(points, side, k, np.array(s)/(4*side)) for s in SHIFTS}
    errors = {law: {rule: [] for rule in RULES} for law in gas}
    maximum = 0.
    for offset in SHIFTS:
        for rule in RULES:
            rows = average(cache, offset, rule)
            if rule == "eight":
                fine = particle_rows(points, 2*side, k, np.array(offset)/(4*side))
                maximum = max(maximum, near(rows, fine, "refined CIC rows"))
            for law, values in gas.items():
                a, u = fields(k, np.vstack((values, rows)), mass, cells)
                diff = a-target
                errors[law][rule].append([rms(diff[:cells]), rms(diff[cells:]), abs(u-energy)])
    return dict(refinement=maximum, errors=errors)


def compare(ordinary, side, stop, index):
    sites, volumes, points, mass, laws = read(ordinary, side, stop, index)
    cells = len(sites)
    modes = half_modes(side)
    ref, _ = continuum(sites, volumes, points, modes)
    coefficients = {}
    for law, (weights, original) in laws.items():
        field, coeff = grid(weights, mass, side, modes)
        near(field, original, "baseline PM force")
        coeff /= np.prod(np.sinc(modes/side)**2, axis=1)
        near(coeff[cells:], particle_rows(points, side, modes, np.zeros(3)), "point FFT")
        coefficients[law] = coeff[:cells]
    bands = {}
    for limit in sorted({1, side//2-1}):
        use = np.max(np.abs(modes), axis=1) <= limit
        gas = {law: rows[:, use] for law, rows in coefficients.items()}
        bands[str(limit)] = run_band(modes[use], ref[:, use], gas, points, side, mass)
    return dict(side=side, stop=stop, index=index,
                ordinary=sha256(ordinary).hexdigest(), bands=bands)


if __name__ == "__main__":
    path, side, stop, index = sys.argv[1:]
    print(json.dumps(compare(Path(path).read_bytes(), int(side), stop, int(index)),
                     allow_nan=False, sort_keys=True, separators=(",", ":")))
