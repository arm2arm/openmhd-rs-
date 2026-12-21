"""Two independent measurements of normal flux for the localized A_z fixtures."""

import numpy as np

from m2c_localized_volume import QUADRATURE_TARGET, gradient
from m2c_polynomial_reference import (
    EPS, FLAT_REMAINDER, GAUSS_REMAINDER, ORDER, PLATEAU, SUPPORT, WIDTH, classify,
    cutoff, monomial, rule,
)


def centered(simplex):
    x = simplex - (np.floor(simplex.mean(axis=1)) + .5)[:, None, :]
    if not np.isfinite(x).all() or np.any(abs(x) >= 1 - SUPPORT - 64 * EPS):
        raise ValueError("ambiguous periodic support chart")
    return x


def segment_rule(order):
    t, w = np.polynomial.legendre.leggauss(order)
    return np.column_stack((1 - t, 1 + t)) / 2, w / 2


POLYNOMIAL = segment_rule(2)
TRANSITION = segment_rule(ORDER)
LOW = rule(5)
HIGH = rule(10)


def line_mean(x, powers, polynomial):
    bary, weight = POLYNOMIAL if polynomial else TRANSITION
    y = np.einsum("ib,tbk->tik", bary, x)
    a = monomial(y, powers)
    if not polynomial:
        a *= cutoff(((y * y).sum(axis=2) - PLATEAU**2) / WIDTH)
    return a @ weight


def circulation(segments, powers):
    """Integrate A_z dz. The segment is already in one short periodic lift."""
    x = centered(segments)
    if x.shape[1:] != (2, 3) or np.any(abs(x[:, 1] - x[:, 0]) >= .5):
        raise ValueError("short segment required")
    if len(powers) != 3 or sum(powers) > 3 or any(type(p) is not int or p < 0 for p in powers):
        raise ValueError("monomial")
    owner = np.arange(len(x))
    value, error = np.zeros(len(x)), np.zeros(len(x))
    visits = np.zeros(len(x), dtype=np.int64)
    dz = segments[:, 1, 2] - segments[:, 0, 2]
    weight = 1.
    for depth in range(14):
        # The same enclosing disk works for the one linear coordinate.
        # The triangle magnitude bound overestimates the segment bound.
        inner, outer, smooth, magnitude = classify(x)
        np.add.at(visits, owner, 1)
        np.add.at(value, owner[inner], weight * line_mean(x[inner], powers, True))
        np.add.at(error, owner[inner | outer], weight * FLAT_REMAINDER)
        np.add.at(value, owner[smooth], weight * line_mean(x[smooth], powers, False))
        np.add.at(error, owner[smooth], weight * GAUSS_REMAINDER * magnitude[smooth])
        split = ~(inner | outer | smooth)
        if not split.any():
            error += EPS * (4096 + 256 * depth + 8 * visits)
            return dz * value, abs(dz) * error + 16 * EPS * abs(value)
        if 2 * np.count_nonzero(split) > 65536:
            raise ArithmeticError("segment budget")
        a, b = np.moveaxis(x[split], 1, 0)
        mid = (a + b) / 2
        x = np.concatenate((np.stack((a, mid), axis=1), np.stack((mid, b), axis=1)))
        owner = np.tile(owner[split], 2)
        weight /= 2
    raise ArithmeticError("unresolved line integral")


def direct(x, powers, normal, quadrature):
    bary, weight = quadrature
    y = np.einsum("ib,tbk->tik", bary, x)
    g = np.einsum("i,tik->tk", weight, gradient(y, powers))
    return g[:, 1] * normal[:, 0] - g[:, 0] * normal[:, 1]


def surface_mean(triangles, powers, normals):
    """Direct analytic curl integrated over a triangle, independent of edge IDs."""
    x = centered(triangles)
    owner = np.arange(len(x))
    value, change = np.zeros(len(x)), np.zeros(len(x))
    weight = 1.
    for depth in range(12):
        close = np.maximum(0., np.maximum(x.min(axis=1), -x.max(axis=1)))
        inside = (x*x).sum(axis=2).max(axis=1) <= PLATEAU**2 - 64*EPS
        outside = (close*close).sum(axis=1) >= SUPPORT**2 + 64*EPS
        np.add.at(value, owner[inside], weight * direct(x[inside], powers, normals[owner[inside]], LOW))
        active = ~(inside | outside)
        x, owner = x[active], owner[active]
        if not len(x):
            return value, change
        high = direct(x, powers, normals[owner], HIGH)
        gap = abs(high - direct(x, powers, normals[owner], LOW))
        done = gap <= QUADRATURE_TARGET
        np.add.at(value, owner[done], weight * high[done])
        np.add.at(change, owner[done], weight * gap[done])
        if done.all():
            return value, change
        if 4 * np.count_nonzero(~done) > 16384:
            raise ArithmeticError("surface budget")
        a, b, c = np.moveaxis(x[~done], 1, 0)
        ab, bc, ca = (a + b)/2, (b + c)/2, (c + a)/2
        x = np.concatenate([np.stack(group, axis=1) for group in
                            ((a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca))])
        owner = np.tile(owner[~done], 4)
        weight /= 4
    raise ArithmeticError("unresolved surface integral")


def references(mesh, fan, vertices, start, powers):
    """Return line and surface fluxes and their absolute numerical estimates."""
    face = fan["face"]
    end = start[fan["end"]]
    keys = np.sort(np.column_stack((start, end)), axis=1)
    pairs, inverse = np.unique(keys, axis=0, return_inverse=True)
    a, b = vertices[pairs.T]
    delta = b - a
    segments = np.stack((a, a + delta - np.rint(delta)), axis=1)
    line, err = np.concatenate([np.column_stack(circulation(segments[i:i+1024], powers))
                                for i in range(0, len(pairs), 1024)]).T
    signed = line[inverse.ravel()] * np.where(start < end, 1., -1.)
    total = np.bincount(face, weights=signed)
    bound = np.bincount(face, weights=err[inverse.ravel()] + 128*EPS*abs(signed))
    points = fan["points"]
    triangles = np.stack((mesh["face"][face], points, points[fan["end"]]), axis=1)
    projected, embedded = np.concatenate([
        np.column_stack(surface_mean(triangles[j:j+512], powers, mesh["normal"][face[j:j+512]]))
        for j in range(0, len(triangles), 512)
    ]).T
    return (total, bound, np.bincount(face, weights=fan["area"] * projected),
            np.bincount(face, weights=fan["area"] * embedded))
