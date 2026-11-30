"""Integrate the registered compact scalar potentials over batches of oriented triangles."""

import itertools

import numpy as np
from compact_field import AMPLITUDE, profile

EPS = np.finfo(np.float64).eps
AMP = float(AMPLITUDE)
# Closed nine-node Newton-Cotes on [0,1], exact through degree nine.
NC = np.array([989, 5888, -928, 10496, -4540, 10496, -928, 5888, 989], dtype=float) / 28350
U, V = np.meshgrid(np.arange(8) / 8, np.arange(9) / 8, indexing="ij")
NODES = np.column_stack((((1 - U) * (1 - V)).ravel(), U.ravel(), ((1 - U) * V).ravel()))
WEIGHTS = (2 * (1 - U) * NC[:8, None] * NC[None, :]).ravel()


def polynomial_mean(triangles, kind, radius, midpoint):
    """A Duffy map gives degree (9,8) including its Jacobian for a degree-eight integrand."""
    values = np.empty(len(triangles))
    for start in range(0, len(triangles), 512):
        end = min(start + 512, len(triangles))
        x = np.einsum("qb,tbi->tqi", NODES, triangles[start:end])
        q = np.einsum("tqi,tqi->tq", x, x)
        if kind == "sphere":
            scalar = AMP * (1 - q / radius**2) ** 4
        else:
            m = midpoint[start:end, None]
            z = q / m - 1
            poly = 1 + z * (0.5 + z * (-1 / 8 + z * (1 / 16 - z * 5 / 128)))
            scalar = AMP * (radius - np.sqrt(m) * poly)
        values[start:end] = scalar @ WEIGHTS
    return values


def local_bounds(triangles, kind, radius):
    """Jensen/secant enclosure; use polynomial moments on wholly interior triangles."""
    close = np.maximum(0, np.maximum(triangles.min(axis=1), -triangles.max(axis=1)))
    qlo = np.maximum(0, np.einsum("td,td->t", close, close) * (1 - 16 * EPS))
    qv = np.einsum("tvd,tvd->tv", triangles, triangles)
    qhi = qv.max(axis=1) * (1 + 16 * EPS) + np.finfo(float).tiny
    total = triangles.sum(axis=1)
    mean = (qv.sum(axis=1) + np.einsum("td,td->t", total, total)) / 12

    def potential(q):
        if kind == "sphere":
            return AMP * np.maximum(0, 1 - q / radius**2) ** 4
        return AMP * np.maximum(0, radius - np.sqrt(q))

    # Integrate a constant to roundoff when all three projected points coincide.
    low = potential(mean + 32 * EPS * qhi)
    f0, f1 = potential(qlo), potential(qhi)
    span = qhi - qlo
    near_constant = span <= 128 * EPS * qhi
    theta = np.clip(
        np.divide(mean - 32 * EPS * qhi - qlo, span, out=np.zeros_like(mean), where=~near_constant),
        0,
        1,
    )
    high = f0 + theta * (f1 - f0)

    inside = qhi <= radius**2 * (1 - 16 * EPS)
    if kind != "sphere":
        inside &= (qlo > 0) & (qhi <= 3 * qlo)
    if inside.any():
        mid = (qlo[inside] + qhi[inside]) / 2
        estimate = polynomial_mean(triangles[inside], kind, radius, mid)
        error = np.zeros_like(mid)
        if kind != "sphere":
            spread = (qhi[inside] - qlo[inside]) / (2 * mid)
            error = AMP * np.sqrt(mid) * (7 / 256) * spread**5 / (1 - spread)
        low[inside] = np.maximum(low[inside], estimate - error)
        high[inside] = np.minimum(high[inside], estimate + error)
    # Covers norm evaluation, the secant and the signed cubature weight sum (<3).
    # The cube chart and accumulated subdivision displacements are handled separately.
    pad = 512 * EPS * AMP
    low = np.maximum(0, low - pad)
    high = np.minimum(AMP * (1 if kind == "sphere" else radius) + pad, high + pad)
    outside = qlo > radius**2 * (1 + 16 * EPS)
    low[outside] = high[outside] = 0.0
    if np.any(high < low) or not np.isfinite(high).all():
        raise ArithmeticError("inconsistent compact triangle bounds")
    return low, high


def projected_means(triangles, kind, radius, widths, budget, max_depth):
    """Reduce uncertainty in each original triangle's mean with its actual area weights."""
    count = len(triangles)
    owner = np.arange(count)
    visits = np.ones(count, dtype=np.int64)
    lo, hi = local_bounds(triangles, kind, radius)
    total_lo, total_hi = lo.copy(), hi.copy()
    weight = 1.0
    for depth in range(max_depth + 1):
        # All additions/subtractions are normalized means with magnitude <= A0.
        # Halving in the bounded local chart perturbs a vertex by at most a few ulps.
        # Sphere and tube Lipschitz bounds are 8*A0/R and A0 respectively.
        slope = 8 * AMP / radius if kind == "sphere" else AMP
        allowance = 64 * EPS * ((visits + 1) * AMP + (depth + 8) * slope)
        unresolved = total_hi - total_lo + 2 * allowance > widths
        if not unresolved.any():
            return np.maximum(0, total_lo - allowance), total_hi + allowance, visits
        keep = unresolved[owner] & (hi - lo > widths[owner] / 4)
        if not keep.any() or depth == max_depth:
            raise ArithmeticError("compact triangle target width unresolved")
        owner = owner[keep]
        visits += 4 * np.bincount(owner, minlength=count)
        if np.any(visits > budget) or len(owner) > 262144:
            raise ArithmeticError("compact triangle subdivision budget exhausted")
        # Remove exactly the contributions of the parents that are being split.
        total_lo -= weight * np.bincount(owner, weights=lo[keep], minlength=count)
        total_hi -= weight * np.bincount(owner, weights=hi[keep], minlength=count)
        a, b, c = np.moveaxis(triangles[keep], 1, 0)
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        triangles = np.concatenate(
            [
                np.stack(child, axis=1)
                for child in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))
            ]
        )
        owner = np.tile(owner, 4)
        weight /= 4
        lo, hi = local_bounds(triangles, kind, radius)
        total_lo += weight * np.bincount(owner, weights=lo, minlength=count)
        total_hi += weight * np.bincount(owner, weights=hi, minlength=count)
    raise ArithmeticError("invalid compact triangle refinement")


def triangle_means(triangles, kind, origin, widths, *, budget=200000, max_depth=18):
    """Scalar potential mean intervals for periodic triangle fans in unit-box coordinates."""
    triangles = np.asarray(triangles, dtype=np.float64)
    origin = np.asarray(origin, dtype=np.float64)
    if (
        triangles.ndim != 3
        or triangles.shape[1:] != (3, 3)
        or not len(triangles)
        or origin.shape != (3,)
        or not np.isfinite(triangles).all()
        or not np.isfinite(origin).all()
        or np.any(np.ptp(triangles, axis=1) > 1 + 32 * EPS)
        or type(budget) is not int
        or budget < 1
        or type(max_depth) is not int
        or not 0 <= max_depth <= 24
    ):
        raise ValueError("unsupported compact triangle chart or budget")
    widths = np.broadcast_to(np.asarray(widths, dtype=float), (len(triangles),))
    if not np.isfinite(widths).all() or np.any(widths <= 0):
        raise ValueError("positive finite compact reference width required")
    radius, _, axes = profile(kind)
    radius = float(radius)
    shifted = triangles[:, :, list(axes)] - origin[list(axes)]
    if np.max(abs(shifted)) > 4:
        raise ValueError("compact reference requires the original or adjacent lifted box charts")
    first = np.ceil(shifted.min(axis=1) - radius - 32 * EPS).astype(int)
    last = np.floor(shifted.max(axis=1) + radius + 32 * EPS).astype(int)
    sizes = np.maximum(0, last - first + 1)
    image_count = np.prod(sizes, axis=1)
    lower = np.zeros(len(widths))
    upper = lower.copy()
    visits = np.zeros(len(widths), dtype=np.int64)
    for path in itertools.product(*(range(k) for k in sizes.max(axis=0))):
        rows = np.flatnonzero(np.all(path < sizes, axis=1))
        for start in range(0, len(rows), 96):
            ix = rows[start : start + 96]
            local = shifted[ix] - (first[ix] + path)[:, None, :]
            lo, hi, cost = projected_means(
                local, kind, radius, widths[ix] / image_count[ix], budget, max_depth
            )
            lower[ix] = np.maximum(0, np.nextafter(lower[ix] + lo, -np.inf))
            upper[ix] = np.nextafter(upper[ix] + hi, np.inf)
            visits[ix] += cost
            if np.any(visits[ix] > budget):
                raise ArithmeticError("periodic compact triangle subdivision budget exhausted")
    if np.any(upper - lower > widths) or not np.isfinite(upper).all():
        raise ArithmeticError("periodic compact-field target width exceeded")
    return lower, upper, visits
