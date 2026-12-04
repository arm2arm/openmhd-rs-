"""Analytic surface integrals for the CF-SPACE localized monomials."""

import math

import numpy as np


PLATEAU = 0.2
SUPPORT = 0.35
WIDTH = SUPPORT**2 - PLATEAU**2
EPS = np.finfo(float).eps
FLAT = 1 / 32
DISK = 0.5
ORDER = 24
GAUSS_REMAINDER = (
    math.factorial(ORDER)**4
    / ((2 * ORDER + 1) * math.factorial(2 * ORDER)**2 * DISK**(2 * ORDER))
)
FLAT_REMAINDER = math.exp(1 / (1 - FLAT) - 1 / FLAT)


def cutoff(s):
    """The registered C-infinity radial cutoff in the squared-radius chart."""
    result = np.where(s <= 0, 1.0, 0.0)
    active = (s > 0) & (s < 1)
    x = s[active]
    logit = 1 / (1 - x) - 1 / x
    tail = np.exp(-np.abs(logit))
    result[active] = np.where(logit >= 0, tail / (1 + tail), 1 / (1 + tail))
    return result


def monomial(x, exponents):
    result = np.ones(x.shape[:-1])
    for axis, power in enumerate(exponents):
        if power:
            result *= (x[..., axis] / SUPPORT)**power
    return result


def potential(points, exponents):
    """Evaluate the scalar multiplier of one Cartesian A component."""
    x = points - np.floor(points) - 0.5
    return cutoff((np.sum(x*x, axis=-1) - PLATEAU**2) / WIDTH) * monomial(x, exponents)


def rule(order):
    nodes, weights = np.polynomial.legendre.leggauss(order)
    nodes = (nodes + 1) / 2
    weights = weights / 2
    u, v = np.meshgrid(nodes, nodes, indexing="ij")
    barycentric = np.column_stack(((1 - u - (1 - u)*v).ravel(), u.ravel(), ((1 - u)*v).ravel()))
    return barycentric, (2 * (1 - u) * weights[:, None] * weights[None, :]).ravel()


POLYNOMIAL_RULE = rule(3)
TRANSITION_RULE = rule(ORDER)


def classify(triangles):
    """Determine where a positive tensor Gauss rule has a Cauchy bound."""
    close = np.maximum(0, np.maximum(triangles.min(axis=1), -triangles.max(axis=1)))
    rmax = np.sqrt(np.max(np.sum(triangles*triangles, axis=2), axis=1))
    smin = (np.sum(close*close, axis=1) - PLATEAU**2) / WIDTH - 64 * EPS
    smax = (rmax*rmax - PLATEAU**2) / WIDTH + 64 * EPS
    flat_inside = smax <= FLAT
    flat_outside = smin >= 1 - FLAT

    # Perturb one Duffy coordinate by a complex increment of radius DISK
    # and keep the other real. The resulting complex x displacement is
    # bounded by DISK times the longest triangle edge.
    edges = triangles - np.roll(triangles, 1, axis=1)
    radius = DISK * np.sqrt(np.max(np.sum(edges*edges, axis=2), axis=1))
    delta = ((2 * rmax + radius) * radius) / WIDTH + 64 * EPS
    lower, upper = smin - delta, smax + delta
    interval = np.flatnonzero(~(flat_inside | flat_outside) & (lower > 0) & (upper < 1))
    l, h, d = smin[interval], smax[interval], delta[interval]
    a, b = lower[interval], upper[interval]

    # Bound the imaginary logit in the middle. Near either end instead
    # bound the modulus of exp(logit) or exp(-logit) by 1/2.
    variation = d * (1 / (l*a) + 1 / ((1 - h)*(1 - b)))
    safe = (
        (d * (1 / a**2 + 1 / (1 - b)**2) <= 1.5)
        | (1 / (1 - h) - 1 / h + variation <= -math.log(2))
        | (1 / (1 - l) - 1 / l - variation >= math.log(2))
    )
    analytic = np.zeros(len(triangles), dtype=bool)
    analytic[interval[safe]] = True
    # |eta| <= 2 in the accepted disks. The Duffy weight 2(1-u) is
    # bounded by 3. Bound monomials of all degrees through three.
    magnitude = 6 * np.maximum(1, ((rmax + radius) / SUPPORT)**3)
    return flat_inside, flat_outside, analytic, magnitude


def integrate(triangles, exponents, use_transition):
    nodes, weights = TRANSITION_RULE if use_transition else POLYNOMIAL_RULE
    result = np.empty(len(triangles))
    for start in range(0, len(triangles), 96):
        end = start + 96
        x = np.einsum("qb,tbi->tqi", nodes, triangles[start:end])
        values = monomial(x, exponents)
        if use_transition:
            values *= cutoff((np.sum(x*x, axis=2) - PLATEAU**2) / WIDTH)
        result[start:end] = np.einsum("tq,q->t", values, weights)
    return result


def triangle_averages(triangles, exponents):
    """Return analytic means, absolute uncertainty estimates and refinement counts."""
    if len(exponents) != 3 or any(type(p) is not int or p < 0 for p in exponents) or sum(exponents) > 3:
        raise ValueError("expected a monomial of degree at most three")
    original = np.asarray(triangles, dtype=float)
    if original.ndim != 3 or original.shape[1:] != (3, 3) or not np.isfinite(original).all():
        raise ValueError("expected finite triangular polygons")
    x = original - (np.floor(original.mean(axis=1)) + 0.5)[:, None, :]
    # An adjacent image of the support ball cannot meet this triangle.
    # This restriction covers the declared periodic Voronoi face charts.
    if np.any(np.abs(x) >= 1 - SUPPORT - 64 * EPS):
        raise ValueError("triangle requires more than one periodic support chart")
    means = np.zeros(len(x))
    uncertainty = np.zeros(len(x))
    visits = np.zeros(len(x), dtype=np.int64)
    owner = np.arange(len(x))
    weight = 1.0
    for depth in range(13):
        np.add.at(visits, owner, 1)
        inside, outside, analytic, magnitude = classify(x)
        np.add.at(means, owner[inside], weight * integrate(x[inside], exponents, False))
        np.add.at(uncertainty, owner[inside | outside], weight * FLAT_REMAINDER)
        np.add.at(means, owner[analytic], weight * integrate(x[analytic], exponents, True))
        np.add.at(uncertainty, owner[analytic], weight * 2 * GAUSS_REMAINDER * magnitude[analytic])
        unresolved = ~(inside | outside | analytic)
        if not unresolved.any():
            # The analytic remainder is separate from allowance for binary64
            # coordinate transforms, quadrature and accumulation.
            uncertainty += EPS * (4096 + 256 * depth + 8 * visits)
            return means, uncertainty, visits
        if depth == 12 or 4 * np.count_nonzero(unresolved) > 65536:
            raise ArithmeticError("localized triangle subdivision budget exhausted")
        a, b, c = np.moveaxis(x[unresolved], 1, 0)
        ab, bc, ca = (a + b)/2, (b + c)/2, (c + a)/2
        x = np.concatenate([
            np.stack(child, axis=1)
            for child in ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))
        ])
        owner = np.tile(owner[unresolved], 4)
        weight /= 4
    raise ArithmeticError("unresolved localized triangle integrals")
