"""Direct cardinal form of the B01 auxiliary velocity and potential update."""
import math

import numpy as np

from origin import BOOSTS
from replay import require
from scalar import images, PHI, POTENTIAL, LIMIT


GUIDE = np.array([1., 2., 3.])/math.sqrt(14.)
JAC_LIMIT = 2.e-12
CONTROLS = ("omit_gradient", "reverse_distortion", "transpose", "omit_reference")


def cloud(weights):
    """Expand three one-dimensional stencils into 64 periodic corner weights."""
    return np.einsum("ni,nj,nk->nijk", *weights).reshape(-1, 64)


def cardinal(q):
    """Value and spatial derivative weights with centered corner derivatives."""
    t = q - np.floor(q)
    j = np.floor(q).astype(int)
    # Coefficients in ascending powers of t, one row per adjacent corner.
    matrix = .5*np.array([[0, -1, 2, -1], [2, 0, -5, 3],
                          [0, 1, 4, -3], [0, 0, -1, 1]])
    v = np.stack((np.ones_like(t), t, t**2, t**3), axis=1)
    g = np.stack((np.zeros_like(t), np.ones_like(t), 2*t, 3*t**2), axis=1)
    # Align columns with physical nodes 0,…,3 even across a periodic seam.
    columns = (np.arange(4)[None, :] - j[:, None] + 1) % 4
    return tuple(np.take_along_axis(x @ matrix.T, columns, axis=1) for x in (v, 4*g))


def auxiliary(points, volume, state, origin):
    n = len(volume)
    require(n > 0 and points.shape == (n, 3) and state.shape == (n, 12)
            and volume.shape == (n,) and np.all(volume > 0) and np.all(state[:, 0] > 0)
            and all(np.isfinite(v).all() for v in (points, volume, state, origin)),
            "bad auxiliary samples")
    q = np.remainder(points - origin, 1.) * 4
    # Cubic B-spline at each corner using the nearest periodic displacement.
    distance = np.abs((q[:, :, None] - np.arange(4) + 2.) % 4 - 2.)
    w = ((2.-distance)**3 - 4.*np.maximum(1.-distance, 0.)**3)/6.
    weights = cloud(w.transpose(1, 0, 2)) * volume[:, None]
    denom = weights.sum(axis=0)
    require(np.all(denom > 0), "empty 4^3 auxiliary node")
    corners = (weights.T @ (state[:, 1:4] / state[:, :1])) / denom[:, None]
    value, diff = zip(*(cardinal(axis) for axis in q.T))
    velocity = cloud(value) @ corners
    jac = np.stack([cloud([diff[k] if k == j else value[k] for k in range(3)]) @ corners
                    for j in range(3)], axis=2)
    return velocity, jac


def gradient(points, volume, phi):
    result = np.empty_like(points)
    for i, size in enumerate(np.cbrt(volume)):
        ids, delta, w = images(points, i, 4.*size)
        x, y, z = (delta/size).T
        basis = np.column_stack((np.ones_like(x), x, y, z, x*x, x*y, x*z, y*y, y*z, z*z))
        fit, _, rank, _ = np.linalg.lstsq(
            w[:, None]*basis, w*(phi[ids]-phi[i]), rcond=None)
        require(rank == 10, "singular scalar gradient")
        result[i] = fit[1:4]/size
    return result


def error(residual, name, limit=LIMIT):
    worst = float(np.max(np.abs(residual)))
    require(math.isfinite(worst) and worst <= limit, f"{name} residual {worst}")
    return worst


def stage(label, points, volume, state, origin, observed):
    """Return independent gauge rates with the recorded physical terms and screen."""
    wave, number = label.split("-")
    require(wave in ("standing", "travelling") and number in ("0", "1", "2")
            and observed.shape == (len(volume), 30) and np.isfinite(observed).all(),
            "rate catalogue")
    reference = np.asarray(BOOSTS[int(number)]) + (GUIDE if wave == "standing" else 0.)
    velocity, jac = auxiliary(points, volume, state, origin)
    phi_grad = gradient(points, volume, state[:, PHI])
    guide = phi_grad + np.cross(velocity - reference, GUIDE)
    distortion = -np.einsum("nij,ni->nj", jac, state[:, POTENTIAL])
    wrong = -np.einsum("nji,ni->nj", jac, state[:, POTENTIAL])
    measured = observed.reshape(-1, 10, 3)
    raw = guide + distortion + measured[:, 6] + measured[:, 7]
    summary = dict(velocity=error(velocity-measured[:, 0], "velocity"),
                   jacobian=error(jac-measured[:, 1:4], "Jacobian", JAC_LIMIT),
                   guide=error(guide-measured[:, 4], "guide"),
                   distortion=error(distortion-measured[:, 5], "distortion"),
                   raw=error(raw-measured[:, 8], "raw"))
    for name, difference in zip(CONTROLS, (guide-phi_grad-measured[:, 4],
                                           -distortion-measured[:, 5], wrong-measured[:, 5],
                                           phi_grad+np.cross(velocity, GUIDE)-measured[:, 4])):
        summary[name] = error(difference, name, math.inf)
    return summary, raw, measured[:, 9]


def update(dt, old, predicted, end, opening, second):
    require(math.isfinite(dt) and dt > 0, "positive step")
    _, first, z0 = opening
    _, star, zs = second
    initial = old[:, POTENTIAL]
    euler = initial + dt*first + z0
    heun = initial + .5*dt*(first+star) + .5*z0 + zs
    return dict(predictor=error(euler-predicted[:, POTENTIAL], "predictor"),
                corrector=error(heun-end[:, POTENTIAL], "corrector"))
