"""An independent repeat with fixed arithmetic order on bounded B01 stencils."""
import numpy as np

from replay import require
from scalar import POTENTIAL, images


def solve_grams(grams, rhs):
    """Fixed-order LDLᵀ, batched over 512 small well-conditioned wave fits."""
    # Check conditioning independently. The singular values enter only the
    # rank check. All projection arithmetic below has an explicit order.
    condition = np.linalg.cond(grams)
    require(np.all(condition < 1e4), "ill-conditioned centroid fit")
    for j in range(10):
        pivot = grams[:, j, j]
        require(np.all(pivot > 0), "nonpositive pivot")
        column = grams[:, j+1:, j]
        factor = column / pivot[:, None]
        grams[:, j+1:, j+1:] -= factor[:, :, None] * column[:, None, :]
        rhs[:, j+1:] -= factor[:, :, None] * rhs[:, j:j+1]
    for j in range(9, -1, -1):
        for k in range(j+1, 10):
            rhs[:, j] -= grams[:, j, k, None] * rhs[:, k]
        rhs[:, j] /= grams[:, j, j, None]
    return rhs


def fit_ordered(points, volume, *states):
    """Condition-checked weighted normal equations for an independent repeat."""
    values = np.column_stack([state[:, POTENTIAL] for state in states])
    grams = np.empty((len(points), 10, 10))
    rhs = np.empty((len(points), 10, values.shape[1]))
    sizes = np.array([float(v) ** (1 / 3) for v in volume])
    for i, size in enumerate(sizes):
        ids, delta, w = images(points, i, 4.0 * size, ordered=True)
        x, y, z = (delta / size).T
        basis = np.column_stack((np.ones_like(x), x, y, z, x*x, x*y, x*z, y*y, y*z, z*z))
        design = w[:, None] * basis
        targets = w[:, None] * (values[ids] - values[i])
        grams[i] = np.einsum("ij,ik->jk", design, design)
        rhs[i] = np.einsum("ij,ik->jk", design, targets)
    coeff = solve_grams(grams, rhs)
    result = ((coeff[:, 1, 0::3] + coeff[:, 2, 1::3] + coeff[:, 3, 2::3])
              / sizes[:, None]).T
    require(np.isfinite(result).all(), "nonfinite potential divergence")
    return result
