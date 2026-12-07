"""Independent volume quadrature of the localized polynomial gradient."""
import numpy as np

from m2c_polynomial_reference import EPS, PLATEAU, SUPPORT, WIDTH, cutoff, monomial


def gradient(shifted, exponents):
    """Gradient at coordinates in the centered chart of one periodic image."""
    s = (np.einsum("...k,...k->...", shifted, shifted) - PLATEAU**2) / WIDTH
    active = (s > 0) & (s < 1)
    ends = s[active]
    tails = np.exp(-abs(1 / (1 - ends) - 1 / ends))
    slope = np.zeros_like(s)
    slope[active] = -tails * (1 / (1 - ends)**2 + 1 / ends**2) / (1 + tails)**2
    exact = shifted * (2 * slope * monomial(shifted, exponents) / WIDTH)[..., None]
    bump = cutoff(s)
    for axis, power in enumerate(exponents):
        if power:
            reduced = list(exponents)
            reduced[axis] -= 1
            exact[..., axis] += power / SUPPORT * bump * monomial(shifted, reduced)
    return exact


def duffy_rule(order):
    nodes, weights = np.polynomial.legendre.leggauss(order)
    nodes = (nodes + 1) / 2
    weights = weights / 2
    u, v, w = np.meshgrid(nodes, nodes, nodes, indexing="ij")
    rest = (1 - u) * (1 - v)
    barycentric = np.column_stack((
        (rest * (1 - w)).ravel(), u.ravel(), ((1 - u) * v).ravel(), (rest * w).ravel()
    ))
    mass = 6 * (1 - u)**2 * (1 - v)
    mass *= weights[:, None, None] * weights[None, :, None] * weights[None, None, :]
    return barycentric, mass.ravel()


# Degree two suffices on the plateau. The degree follows from
# differentiating a monomial of degree at most three.
SMALL = (5 - np.sqrt(5)) / 20
PLATEAU_RULE = (np.full((4, 4), SMALL) + (1 - 4 * SMALL) * np.eye(4), np.full(4, 0.25))
LOW_RULE = duffy_rule(4)
HIGH_RULE = duffy_rule(8)
EDGES = np.array([(a, b) for a in range(4) for b in range(a + 1, 4)])
QUADRATURE_TARGET = 2e-7 / SUPPORT


def integrate(tetrahedra, exponents, rule):
    points, weights = rule
    means = np.empty((len(tetrahedra), 3))
    for start in range(0, len(tetrahedra), 64):
        end = start + 64
        x = np.einsum("qi,tik->tqk", points, tetrahedra[start:end])
        means[start:end] = np.einsum("q,tqk->tk", weights, gradient(x, exponents))
    return means


def tetrahedral_means(tetrahedra, exponents):
    """Volume means and embedded changes on original tetrahedra.

    The embedded change controls subdivision. The scientific reference also
    compares each total cell integral against the independent face oracle.
    """
    tetrahedra = np.asarray(tetrahedra, dtype=float)
    if tetrahedra.shape[1:] != (4, 3) or not np.isfinite(tetrahedra).all():
        raise ValueError("expected finite tetrahedron vertices")
    x = tetrahedra - (np.floor(tetrahedra.mean(axis=1)) + 0.5)[:, None, :]
    if np.any(np.abs(x) >= 1 - SUPPORT - 64 * EPS):
        raise ValueError("tetrahedron requires more than one periodic support chart")
    owner = np.arange(len(x))
    means = np.zeros((len(x), 3))
    changes = np.zeros(len(x))
    visits = np.zeros(len(x), dtype=np.int64)
    weight = 1.0
    for depth in range(21):
        np.add.at(visits, owner, 1)
        close = np.maximum(0, np.maximum(x.min(axis=1), -x.max(axis=1)))
        outside = np.einsum("...k,...k->...", close, close) >= SUPPORT**2 + 64*EPS
        inside = np.max(np.einsum("...k,...k->...", x, x), axis=1) <= PLATEAU**2 - 64*EPS
        np.add.at(means, owner[inside], weight * integrate(x[inside], exponents, PLATEAU_RULE))
        pending = ~(outside | inside)
        x, owner = x[pending], owner[pending]
        if len(x) == 0:
            return means, changes, visits
        high = integrate(x, exponents, HIGH_RULE)
        low = integrate(x, exponents, LOW_RULE)
        gap = np.max(np.abs(high - low), axis=1)
        accept = gap <= QUADRATURE_TARGET
        np.add.at(means, owner[accept], weight * high[accept])
        np.add.at(changes, owner[accept], weight * gap[accept])
        x, owner = x[~accept], owner[~accept]
        if len(x) == 0:
            return means, changes, visits
        if depth == 20 or len(owner)*2 > 65536:
            raise ArithmeticError("localized tetrahedron subdivision budget exhausted")
        a, b = EDGES.T
        edge = x[:, a, :] - x[:, b, :]
        edges = EDGES[np.argmax(np.einsum("...k,...k->...", edge, edge), axis=1)]
        rows = np.arange(len(x))
        midpoint = 0.5 * (x[rows, edges[:, 0]] + x[rows, edges[:, 1]])
        first, second = x.copy(), x.copy()
        first[rows, edges[:, 0]] = midpoint
        second[rows, edges[:, 1]] = midpoint
        x = np.concatenate((first, second))
        owner = np.tile(owner, 2)
        weight *= 0.5
    raise ArithmeticError("unresolved tetrahedron integrals")
