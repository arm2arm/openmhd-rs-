"""An independent quadratic fit and Heun cleaning check for the 8³ B01 box."""
import numpy as np

from replay import require

LIMIT = 2e-13
GAMMA = 5.0 / 3.0
# Offsets in a row of 5 integrated gas components, A, phi and B.
POTENTIAL = slice(5, 8)
PHI = 8
FIELD = slice(9, 12)


def images(points, owner, radius, *, ordered=False):
    """Enumerate all unit-cube lifts intersecting the support, including ties."""
    require(0 < radius < np.sqrt(0.5), "radius outside the two-image algorithm")
    delta = points - points[owner]
    delta -= np.rint(delta)
    # A non-nearest lift is at least 1/2 away in each shifted direction.
    # R² < 1/2 excludes shifts in two directions at once.
    peer, axis = np.nonzero(np.abs(delta) >= 1.0 - radius)
    extra = delta[peer].copy()
    extra[np.arange(len(peer)), axis] -= np.sign(extra[np.arange(len(peer)), axis])
    offsets = np.concatenate((delta, extra))
    ids = np.concatenate((np.arange(len(points)), peer))
    if ordered:
        x, y, z = offsets.T
        q = (x*x + y*y + z*z) / radius**2
    else:
        q = np.einsum("ij,ij->i", offsets, offsets) / radius**2
    keep = q < 1
    return ids[keep], offsets[keep], (1.0 - q[keep]) ** 2


def fit_divergence(points, volume, *states):
    """SVD, independently of the solver's support index, exact gaps and QR."""
    values = np.column_stack([state[:, POTENTIAL] for state in states])
    result = np.empty((len(states), len(points)))
    for i, size in enumerate(np.cbrt(volume)):
        ids, delta, w = images(points, i, 4.0 * size)
        x, y, z = (delta / size).T
        basis = np.column_stack((np.ones_like(x), x, y, z, x*x, x*y, x*z, y*y, y*z, z*z))
        coeff, _, rank, _ = np.linalg.lstsq(
            w[:, None] * basis, w[:, None] * (values[ids] - values[i]), rcond=None)
        require(rank == 10, "singular centroid fit")
        result[:, i] = (coeff[1, 0::3] + coeff[2, 1::3] + coeff[3, 2::3]) / size
    require(np.isfinite(result).all(), "nonfinite potential divergence")
    return result


def source(volume, state, div_a):
    require(np.isfinite(state).all() and np.isfinite(volume).all()
            and np.all(volume > 0) and np.all(state[:, 0] > 0), "invalid state")
    mass = state[:, 0]
    rho = mass / volume
    kinetic = np.sum(state[:, 1:4] ** 2, axis=1) / (2 * mass)
    magnetic = 0.5 * np.sum(state[:, FIELD] ** 2, axis=1)
    pressure = (GAMMA - 1) * ((state[:, 4] - kinetic) / volume - magnetic)
    require(np.all(pressure > 0) and np.isfinite(pressure).all(), "invalid gas pressure")
    cs2 = GAMMA * pressure / rho
    radius = np.cbrt(3 * volume / (4 * np.pi))
    divergence = cs2 * div_a
    damping = 0.15 * np.sqrt(cs2) * state[:, PHI]
    rate = divergence - damping / radius
    require(np.isfinite(rate).all(), "nonfinite cleaning source")
    return rate, divergence, damping, radius


def check_step(dt, old, star, end, opening, predicted):
    rate, _, _, radius = opening
    second, divergence, damping, new_radius = predicted
    phi = old[:, PHI]
    require(dt > 0 and np.isfinite(dt), "invalid step")

    def error(value):
        require(np.isfinite(value).all(), "nonfinite residual")
        return float(np.max(np.abs(value)))

    def corrected(trial):
        return error(end[:, PHI] - (phi + (0.5 * dt) * (rate + trial)))

    predictor = error(star[:, PHI] - (phi + dt * rate))
    corrector = corrected(second)
    require(predictor <= LIMIT, f"predictor cleaning residual {predictor}")
    require(corrector <= LIMIT, f"corrector cleaning residual {corrector}")
    return dict(predictor=predictor, corrector=corrector,
                omit_divergence=corrected(-damping / new_radius),
                omit_damping=corrected(divergence),
                freeze_radius=corrected(divergence - damping / radius),
                freeze_source=corrected(rate), phi_span=float(np.ptp(phi)))
