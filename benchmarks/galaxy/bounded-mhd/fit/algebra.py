"""Independent exact constraints and high-precision reference algebra (REANA only)."""

from fractions import Fraction as F
import json
from math import factorial, prod
from pathlib import Path

import mpmath as mp

HERE = Path(__file__).resolve().parent
AXES = 'xyz'


def load(name):
    return json.loads((HERE / name).read_text(encoding='ascii'))


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def real(x):
    return mp.mpf(x.numerator) / x.denominator if isinstance(x, F) else mp.mpf(x)


def matrix(rows):
    return mp.matrix([[real(x) for x in row] for row in rows])


def maximum(a):
    return max(map(abs, a), default=mp.mpf(0))


def check(actual, reference, label):
    ratio = maximum(actual - reference) / max(1, maximum(reference))
    require(ratio <= mp.mpf('1e-45'), f'{label} internal residual {ratio}')
    return ratio


def block(rows, copies):
    m, n = len(rows), len(rows[0])
    return [[rows[i % m][j % n] if i // m == j // n else F(0)
             for j in range(n * copies)] for i in range(m * copies)]


def eliminate(rows, width):
    """Scan once. Each reduced row carries its linear combination of retained rows."""
    echelon = []
    deps = {}
    keep = []
    for i, original in enumerate(rows):
        row = list(map(F, original))
        combination = {i: F(1)}
        for pivot, previous, coeff in echelon:
            t = row[pivot]
            if t:
                row = [x - t * y for x, y in zip(row, previous)]
                for k, s in coeff.items():
                    combination[k] = combination.get(k, F(0)) - t * s
        pivot = next((j for j, v in enumerate(row) if v), None)
        if pivot is None:
            deps[str(i)] = {str(k): str(-s) for k, s in combination.items() if k != i and s}
            continue
        t = row[pivot]
        echelon.append((pivot, [x / t for x in row],
                        {k: v / t for k, v in combination.items() if v}))
        keep.append(i)
    free = sorted(set(range(width)) - {p for p, _, _ in echelon})
    null = [[F(int(j == k)) for k in free] for j in range(width)]
    for p, row, _ in reversed(echelon):
        for k in range(len(free)):
            null[p][k] = -sum(row[j] * null[j][k] for j in range(width) if j != p)
    return keep, deps, null


def term(alpha, point, derivative=(0, 0, 0)):
    # Derivative in d, with factorial scaling. Python defines 0**0 as one.
    diff = [int(a) - int(b) for a, b in zip(alpha, derivative)]
    if min(diff) < 0:
        return F(0)
    return prod(F(x)**e / factorial(e) for x, e in zip(point, diff))


def unpack(literal, basis, components, planes):
    """Read sparse L and independently verify it by tangential differentiation."""
    n = len(basis) * len(components)
    offsets = {wall: F(o) for wall, o, _ in planes}
    raw, identities = [], []
    for wall, trace, t, entries, _ in literal['raw']:
        axis = AXES.index(wall[0])
        which = wall[0] if trace == 'dnAn' else trace
        d = [F(0)] * 3
        d[axis] = offsets[wall]
        partial = list(map(int, t))
        partial[axis] = int(trace == 'dnAn')
        expected = [term(power, d, partial) if k == which else F(0)
                    for k in components for power in basis]
        row = [F(0)] * n
        for col, value in entries:
            row[col] = F(value)
        require(row == expected, 'literal does not equal restricted Taylor coefficient')
        identities.append([wall, trace, t])
        raw.append(row)
    keep, dependencies, z = eliminate(raw, n)
    require(keep == [i for i, r in enumerate(literal['raw']) if r[-1] is None],
            'intersection certificate disagrees with exact elimination')
    # Columns are Taylor coefficients at d=0 of the explicit shifted monomials.
    centre = [F(0)] * 3
    for wall, o, _ in planes:
        centre[AXES.index(wall[0])] = -F(o)
    shifted = [[term(p, centre, derivative) if k == q else F(0)
                for q, p in literal['shifted_basis']]
               for k in components for derivative in basis]
    d = n - len(keep)
    require(d == len(literal['shifted_basis']), 'wrong null dimension')
    if d:
        require(len(eliminate(shifted, d)[0]) == d, 'shifted basis dependent')
        for row in raw:
            for j in range(d):
                require(sum(v * shifted[i][j] for i, v in enumerate(row)) == 0,
                        'inadmissible polynomial in literal basis')
    return raw, dict(identities=identities, retained=keep, dependencies=dependencies,
                     null=z, shifted=shifted, dimension=d)


def svd_solve(design):
    """Tall full-rank pseudoinverse. mpmath returns V transposed."""
    u, sigma, vt = mp.svd_r(design, full_matrices=False)
    require(len(sigma) == design.cols and min(sigma) > 0, 'unresolved high-precision SVD')
    pinv = vt.T * mp.diag([1 / s for s in sigma]) * u.T
    check(pinv * design, mp.eye(design.cols), 'SVD left inverse')
    return pinv, sigma


def solve(m_rows, weight_squared, info):
    """Use a rational free-column basis, never the numerical O2a completion."""
    z = matrix(info['null'])
    m = matrix(m_rows)
    w = mp.diag([mp.sqrt(real(s)) for s in weight_squared])
    root = mp.diag([mp.sqrt(w[i, i]) for i in range(w.rows)])
    reduced = m * z
    pinv, singular = svd_solve(root * reduced)
    k = z * pinv * root
    # Second derivation uses the explicit geometric basis in the normal equations.
    b = matrix(info['shifted'])
    a = m * b
    direct = b * (a.T * w * a)**-1 * a.T * w
    check(k, direct, 'SVD vs shifted polynomial normal equations')
    check(k * m * b, b, 'full basis recovery')
    check(a.T * w * (m * k - mp.eye(m.rows)), mp.zeros(a.cols, m.rows),
          'weighted stationary residual')
    return k, w, singular


def evaluate(basis, components, point, h):
    """Value, physical derivatives and physical curl/gradient rows on coefficients."""
    value = matrix(block([[term(p, point) for p in basis]], len(components)))
    grad = matrix(block([[term(p, point, d) / h for p in basis]
                         for d in ('100', '010', '001')], len(components)))
    if len(components) == 1:
        return dict(value=value, derivatives=grad, grad=grad)
    curl = mp.matrix(3, grad.cols)
    for i in range(3):
        j, k = (i + 1) % 3, (i + 2) % 3
        for col in range(grad.cols):
            curl[i, col] = grad[3*k + j, col] - grad[3*j + k, col]
    div = grad[0, :] + grad[4, :] + grad[8, :]
    return dict(value=value, derivatives=grad, curl=curl, div=div)


def spectrum(a):
    s = mp.svd_r(a, compute_uv=False)
    # This is a diagnostic only. Tiny singular values do not remove real columns.
    return dict(singular=s, near_count=sum(x <= s[0] * mp.mpf('1e-14') for x in s),
                right_excess=max(0, a.cols - a.rows), left_excess=max(0, a.rows - a.cols))
