"""Dimensionless polygon moments and a constrained correction to a cubic trace."""

from itertools import combinations_with_replacement

import numpy as np
from scipy.linalg import qr, solve_triangular


TERMS = [p for d in range(5) for p in combinations_with_replacement(range(3), d)]
BLOCKS = []
for degree in range(1, 5):
    products = [t for t in TERMS if len(t) == degree]
    BLOCKS.append((np.array([TERMS.index(t[:-1]) for t in products]),
                   np.array([t[-1] for t in products])))
CUBIC_AXES = np.array(TERMS[10:20]).T
GAUSS, WEIGHT = np.polynomial.legendre.leggauss(3)
GAUSS = (GAUSS+1)/2
WEIGHT = WEIGHT/2


def design(x):
    out = np.empty(x.shape[:-1]+(35,))
    out[..., 0] = 1.
    start = 1
    for parent, axis in BLOCKS:
        end = start + len(parent)
        out[..., start:end] = out[..., parent] * x[..., axis]
        start = end
    return out


def polygon_targets(d, e, area):
    """Fan offsets have shape (faces, edges, 3) in the scaled face chart."""
    if not np.all(area > 0):
        raise ValueError("nonpositive fan triangle")
    fraction = area / area.sum(axis=1)[:, None]

    def average(points):
        return np.einsum("fe,fek->fk", fraction, design(points))

    # Integrate the homogeneous fourth-degree terms radially, then along
    # the edge. The radial integral contributes 2/(degree+2).
    fourth = np.zeros((len(area), 15))
    for k, weight in enumerate((7, 32, 12, 32, 7)):
        fourth += weight / 270 * average(((4-k)*d + k*e) / 4)[..., 20:]
    # Independent quadrature on the entire triangle.
    duffy = np.zeros((len(area), 35))
    for u, a in zip(GAUSS, WEIGHT):
        for v, b in zip(GAUSS, WEIGHT):
            duffy += 2*(1-u)*a*b * average(u*d + (1-u)*v*e)
    return fourth, duffy


def native_face_basis(delta, covariance, third):
    """Physical evaluation row in the native cubic Taylor ordering."""
    second = np.outer(delta, delta) + covariance
    i, j, k = CUBIC_AXES
    cubic = (delta[i]*delta[j]*delta[k] + delta[i]*covariance[j, k]
             + delta[j]*covariance[i, k] + delta[k]*covariance[i, j] + third)
    return np.concatenate(([1.], delta, 0.5*np.diag(second),
                           second[[0, 0, 1], [1, 2, 2]], cubic))


def lifted_row(supports, centers, face, l, r, shift, covariance, third, h):
    """Keep distinct periodic images of a real owner as separate samples."""
    parts, rows = [], []
    for owner, image in ((l, np.zeros(3, dtype=np.int64)), (r, shift)):
        keys, coefficients = supports[owner]
        lifted = keys.copy()
        lifted[:, 1:] += image
        parts.append(lifted)
        basis = native_face_basis(face - (centers[owner] + image), covariance, third)
        weights = 0.5 * (coefficients @ basis)
        # Native coefficients multiply (sample - first), with the original
        # first value restored in the intercept before face evaluation.
        weights[0] = 0.5 - weights[1:].sum()
        rows.append(weights)
    union, index = np.unique(np.vstack(parts), axis=0, return_inverse=True)
    a = np.bincount(index.ravel(), weights=np.concatenate(rows))
    positions = centers[union[:, 0]] + union[:, 1:]
    return union, design((positions - face) / h), a


def normalized(x, a, target):
    if len(x) <= 35:
        raise ValueError("quartic fit must be overdetermined")
    scale = np.linalg.norm(x, axis=0)
    if not (np.all(scale > 0) and np.isfinite(scale).all()):
        raise ValueError("invalid design columns")
    residual = np.zeros(35)
    residual[20:] = target - a @ x[:, 20:]
    return x / scale, residual / scale


def correct(x, a, target):
    """Minimum Euclidean update in the column space of the design."""
    scaled, rhs = normalized(x, a, target)
    q, r, permutation = qr(scaled, pivoting=True, mode="economic")
    pivots = abs(np.diag(r))
    ratio = pivots.min() / pivots.max()
    if ratio < 1e-10:
        raise ValueError("quartic pivot ratio")
    condition = np.linalg.cond(r, p=1)
    if not condition <= 1e8:
        raise ValueError("quartic triangular condition")
    delta = q @ solve_triangular(r, rhs[permutation], trans="T")
    return a + delta, ratio, condition


def reverse_check(x, a, target):
    """Independently solve the underdetermined transposed system by SVD."""
    scaled, rhs = normalized(x, a, target)
    delta, _, rank, singular = np.linalg.lstsq(scaled.T, rhs, rcond=1e-10)
    if rank != 35:
        raise ValueError("quartic SVD rank")
    return a + delta, singular[-1]/singular[0]
