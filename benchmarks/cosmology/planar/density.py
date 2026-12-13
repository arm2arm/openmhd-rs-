"""Matched CIC assignment for archived comoving planar positions."""
import numpy as np

from run_case import L


def deposit(xy, n=64):
    """Mean-normalized periodic CIC density on nodes, ordered y, x."""
    p = xy.reshape(-1, 2) * (n/L)
    base = np.floor(p).astype(int)
    weights = p - base
    mass = np.zeros((n, n))
    for j in (0, 1):
        for i in (0, 1):
            w = ((weights[:, 0] if i else 1 - weights[:, 0]) *
                 (weights[:, 1] if j else 1 - weights[:, 1]))
            np.add.at(mass, ((base[:, 1]+j) % n, (base[:, 0]+i) % n), w)
    return mass * (n*n / len(p))
