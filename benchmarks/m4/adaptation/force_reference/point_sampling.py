"""Isolate point-sampling errors on the common 26 modes of a frozen state."""
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np

from reference import (TAU, acceleration, continuum, grid, half_modes, near,
                       particle_cic)
from replay import read, rms


def interlaced(points, n, k):
    """Average eight half-cell lattice phases before scatter and gather."""
    def rows(side, shift):
        weights = particle_cic(points-shift, side)
        nodes = np.indices((side,)*3)[::-1].reshape(3, -1).T/side + shift
        return weights@np.exp(1j*TAU*(nodes@k.T))/np.prod(np.sinc(k/side)**2, axis=1)

    values = sum(rows(n, np.array(b)/(2*n)) for b in product((0, 1), repeat=3))/8
    # The CIC refinement identity makes the corrected interlace equal to a
    # fine point assignment on 2N. Retain the original set of frequencies.
    near(values, rows(2*n, 0.), "interlaced point rows")
    return values


def compare_points(ordinary, side, stop="one", index=0):
    sites, volumes, points, mass, laws = read(ordinary, side, stop, index)
    cells = len(sites)
    k = half_modes(3)
    direct, _ = continuum(sites, volumes, points, k)
    target = acceleration(k, direct, mass, cells)[2]
    refined = interlaced(points, side, k)
    results = {}
    for law, (weights, original) in laws.items():
        field, coeff = grid(weights, mass, side, k)
        near(field, original, "baseline PM force")
        coeff /= np.prod(np.sinc(k/side)**2, axis=1)
        result = {}
        for label, particles in [("same", coeff[cells:]), ("interlaced", refined),
                                 ("exact", direct[cells:])]:
            rows = np.vstack((coeff[:cells], particles))
            diff = acceleration(k, rows, mass, cells)[2] - target
            result[label] = dict(gas=rms(diff[:cells]), dm=rms(diff[cells:]))
        results[law] = result
    return dict(side=side, stop=stop, index=index,
                ordinary=sha256(ordinary).hexdigest(), results=results)


if __name__ == "__main__":
    path, side, stop, index = sys.argv[1:]
    print(json.dumps(compare_points(Path(path).read_bytes(), int(side), stop, int(index)),
                     allow_nan=False, sort_keys=True))
