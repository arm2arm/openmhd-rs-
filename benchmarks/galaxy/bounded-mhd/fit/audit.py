"""O2a decision audit. Never used for a reference coefficient or field value.

Each scalar carries a binary64 score path and a separate outward interval
for the exact expression with that path's fixed pivots and signs.
"""

from decimal import Context, Decimal as D, ROUND_CEILING, ROUND_FLOOR
from fractions import Fraction
import math

from algebra import require

LOW = Context(prec=120, rounding=ROUND_FLOOR)
HIGH = Context(prec=120, rounding=ROUND_CEILING)
RHO, KAPPA = D('1e-10'), D('1e8')
UNKNOWN = 'BoundaryQRDecisionUnresolved'


def classify(ratio, condition, divisor=(1, 1)):
    r, k, v = ([D(x) for x in pair] for pair in (ratio, condition, divisor))
    if (not all(x.is_finite() for x in r + k + v)
            or any(a > b for a, b in (r, k, v)) or v[0] <= 0 <= v[1]
            or r[0] < RHO <= r[1] or k[0] <= KAPPA < k[1]):
        return UNKNOWN
    if r[1] < RHO:
        return 'rank-ratio'
    return 'condition' if k[0] > KAPPA else 'admissible'


class Bound:
    __slots__ = ('f', 'lo', 'hi')

    def __init__(self, value, lo=None, hi=None):
        self.f = float(value)
        if not math.isfinite(self.f):
            raise ArithmeticError(UNKNOWN)
        if lo is None:
            v = Fraction(value)
            n, d = D(v.numerator), D(v.denominator)
            lo, hi = LOW.divide(n, d), HIGH.divide(n, d)
        self.lo, self.hi = lo, hi

    def __neg__(self):
        return Bound(-self.f, self.hi.copy_negate(), self.lo.copy_negate())

    def __add__(self, y):
        return Bound(self.f + y.f, LOW.add(self.lo, y.lo), HIGH.add(self.hi, y.hi))

    def __sub__(self, y):
        return self + (-y)

    def __mul__(self, y):
        if self.lo == self.hi == 0 and self.f == 0:
            return self
        if y.lo == y.hi == 0 and y.f == 0:
            return y
        pairs = [(x, s) for x in (self.lo, self.hi) for s in (y.lo, y.hi)]
        return Bound(self.f * y.f, min(LOW.multiply(x, s) for x, s in pairs),
                     max(HIGH.multiply(x, s) for x, s in pairs))

    def __truediv__(self, y):
        if y.lo <= 0 <= y.hi or y.f == 0:
            raise ArithmeticError(UNKNOWN)
        inv = Bound(1 / y.f, LOW.divide(1, y.hi), HIGH.divide(1, y.lo))
        p = self * inv
        return Bound(self.f / y.f, p.lo, p.hi)

    def root(self):
        if self.lo < 0:
            raise ArithmeticError(UNKNOWN)
        # Decimal.sqrt rounds to nearest even independently of context rounding.
        lo = LOW.next_minus(LOW.sqrt(self.lo)) if self.lo else D(0)
        hi = HIGH.next_plus(HIGH.sqrt(self.hi)) if self.hi else D(0)
        return Bound(math.sqrt(self.f), lo, hi)

    def interval(self):
        # Include the observed rounded path as well as the exact fixed-branch value.
        f = D.from_float(self.f)
        return [str(min(self.lo, f)), str(max(self.hi, f))]


ZERO, ONE, TWO = Bound(0), Bound(1), Bound(2)


def norm(values):
    scale, sumsq = 0., 1.
    lo, hi = D(0), D(0)
    for x in values:
        # Direct sums of interval squares in the wider decimal exponent range
        # enclose the mathematical norm even when scaled binary scores tie.
        l, r = x.lo.copy_abs(), x.hi.copy_abs()
        low = D(0) if x.lo <= 0 <= x.hi else min(l, r)
        upper = max(l, r)
        lo = LOW.add(lo, LOW.multiply(low, low))
        hi = HIGH.add(hi, HIGH.multiply(upper, upper))
        a = abs(x.f)
        if a > scale:
            t = scale / a
            sumsq, scale = 1. + sumsq * (t * t), a
        elif a:
            t = a / scale
            sumsq += t * t
    root = Bound(0, lo, hi).root()
    return Bound(scale * math.sqrt(sumsq), root.lo, root.hi)


def dot(a, b):
    return sum((x * y for x, y in zip(a, b)), ZERO)


def reflect(row, v, tau, start):
    f = tau * dot(v, row[start:])
    for j, x in enumerate(v, start):
        row[j] = row[j] - f * x


def condition(r):
    n = len(r)
    inv = [[ZERO] * n for _ in range(n)]
    for j in range(n):
        for i in reversed(range(n)):
            x = ONE if i == j else ZERO
            s = sum((r[i][k] * inv[k][j] for k in range(i + 1, n)), ZERO)
            inv[i][j] = (x - s) / r[i][i]

    def frobenius(rows):
        return norm(rows[i][j] for j in range(n) for i in range(n))

    kappa = (frobenius(r) * frobenius(inv)).interval()
    rho = [(r[i][i] / r[0][0]).interval() for i in range(n)]
    decisions = [classify(pair, kappa) for pair in rho]
    verdict = next((v for v in (UNKNOWN, 'rank-ratio', 'condition') if v in decisions),
                   'admissible')
    return dict(kappa_F=kappa, rho=rho, verdict=verdict)


def factor(columns, ids, complete):
    """Audit scaled inputs without calling production code. No least squares here."""
    m, n = len(columns[0]), len(columns)
    q = [[ONE if i == j else ZERO for j in range(m)] for i in range(m)] if complete else []
    ids = list(ids)
    beta_signs, scores = [], []
    for i in range(n):
        tails = {j: norm(columns[j][i:]) for j in range(i, n)}
        j = min(tails, key=lambda a: (-tails[a].f, ids[a]))
        scores.append([[ids[a], tails[a].f.hex()] for a in range(i, n)])
        if tails[j].f == 0:
            return dict(verdict='rank'), []
        beta = -tails[j] if columns[j][i].f >= 0 else tails[j]
        beta_signs.append(1 if beta.f > 0 else -1)
        columns[i], columns[j] = columns[j], columns[i]
        ids[i], ids[j] = ids[j], ids[i]
        v = columns[i][i:]
        v[0] = v[0] - beta
        tau = TWO / dot(v, v)
        for col in columns[i + 1:]:
            reflect(col, v, tau, i)
        for row in q:
            reflect(row, v, tau, i)
        columns[i][i:] = [beta] + [ZERO] * (m - i - 1)
    r = [[columns[j][i] if sign > 0 else -columns[j][i] for j in range(n)]
         for i, sign in enumerate(beta_signs)]
    audit = dict(pivots=ids, beta_signs=beta_signs, scores=scores,
                 R=[[x.f for x in row] for row in r], **condition(r))
    z = []
    if complete:
        signs = []
        for j in range(n, m):
            peak = max(range(m), key=lambda k: abs(q[k][j].f))
            signs.append(1 if q[peak][j].f >= 0 else -1)
        z = [[row[j] if signs[j-n] > 0 else -row[j] for j in range(n, m)] for row in q]
        audit.update(null_signs=signs, Z=[[x.f for x in row] for row in z])
    return audit, z


def constraint(rows, keep):
    cols = []
    for i in keep:
        col = [Bound(x) for x in rows[i]]
        size = norm(col)
        cols.append([x / size for x in col])
    return factor(cols, keep, True)


def reduced(columns):
    scales = [norm(c) for c in columns]
    if any(s.f == 0 for s in scales):
        return dict(verdict='zero-scale')
    scaled = [[x / size for x in col] for col, size in zip(columns, scales)]
    audit, _ = factor(scaled, range(len(columns)), False)
    audit.update(scales=[s.f for s in scales], scale_bounds=[s.interval() for s in scales])
    return audit


def decision(raw, keep, design, w2):
    if keep:
        trace, z = constraint(raw, keep)
        if trace['verdict'] != 'admissible':
            return dict(constraint=trace, verdict=trace['verdict'])
    else:
        trace = None
        z = [[ONE if i == j else ZERO for j in range(len(design[0]))]
             for i in range(len(design[0]))]
    m = [[Bound(x) for x in row] for row in design]
    # O1 specifies a reciprocal *after* the first square root. Replacing it
    # by sqrt(w_squared) on the score path can change binary64 pivot ties.
    root = [(ONE / Bound(1 / t).root()).root() for t in w2]
    cols = [[w * dot(row, col) for row, w in zip(m, root)] for col in zip(*z)]
    fit = reduced(cols)
    require(fit['verdict'] != UNKNOWN, 'O2b bounds straddle the threshold')
    return dict(constraint=trace, fit=fit, verdict=fit['verdict'])
