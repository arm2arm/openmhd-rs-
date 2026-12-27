"""Package a serial O2a/b factor or a matched constraint and weighted fit."""

from dataclasses import dataclass, field
from decimal import Context, Decimal, ROUND_CEILING, ROUND_FLOOR, Underflow
from fractions import Fraction
import json
import math
import struct
import sys


class Rejected(ValueError):
    """A malformed witness, unsupported arithmetic or inconsistent replay."""


def _require(ok, label):
    if not ok:
        raise Rejected(label)


def _decode(raw):
    def unique(pairs):
        obj = dict(pairs)
        _require(len(obj) == len(pairs), "json.duplicate")
        return obj

    def invalid_number(token):
        raise Rejected("json.number")

    _require(type(raw) is bytes, "json.bytes")
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique,
                         parse_float=invalid_number, parse_constant=invalid_number)
    except Rejected:
        raise
    except (ValueError, RecursionError) as exc:
        raise Rejected("json.invalid") from exc
    keys = {"kind", "ids", "pivots", "scores", "beta_signs", "null_signs",
            "cuts", "metrics", "verdict"}
    _require(type(obj) is dict and obj.keys() == keys, "wire.keys")
    return obj


def _list(value, size, label):
    _require(type(value) is list and len(value) == size, label)
    return value


def _integers(actual, expected, label):
    _require(type(actual) is list and all(type(x) is int for x in actual)
             and actual == expected, label)


def _endpoint(parts):
    sign, exponent, words = _list(parts, 3, "endpoint.shape")
    _require(type(sign) is int and sign in (-1, 0, 1), "endpoint.sign")
    _require(type(exponent) is int and exponent == -288, "endpoint.exponent")
    _list(words, 16, "endpoint.length")
    _require(all(type(w) is int and 0 <= w < 2**32 for w in words), "endpoint.word")
    magnitude = sum(w << (32 * i) for i, w in enumerate(words))
    _require((sign == 0) == (magnitude == 0), "endpoint.zero")
    # Exact terminating decimal. No ambient precision, floor or binary64 conversion.
    return Decimal(f"{sign * magnitude * 5**288}e-288") if sign else Decimal(0)


_DOWN = Context(prec=120, rounding=ROUND_FLOOR)
_UP = Context(prec=120, rounding=ROUND_CEILING)
_DOWN.traps[Underflow] = _UP.traps[Underflow] = True


def _normal(x):
    return type(x) is float and math.isfinite(x) and abs(x) >= sys.float_info.min


def _bits(score):
    # Comparing to this encoding also checks case, length and finiteness on the wire.
    return struct.pack(">d", score).hex()


# Shadow only the information needed for Rust Value::neg and its zero
# shortcuts. A point is a signed integer in units of 2^-288. None denotes
# positive native width. Outward rounding cannot collapse a nonconstant
# interval to a point. The exception for products is an exact zero factor.
# Neither witness endpoints nor widened decimal cuts determine this state.
_GRID = 1 << 288
_UNSET = object()


def _point(numerator, denominator):
    q, remainder = divmod(numerator, denominator)
    _require(-(1 << 512) < q and q + bool(remainder) < (1 << 512), "grid.range")
    return None if remainder else q


def _sum_point(a, b):
    return None if a is None or b is None else _point(a + b, 1)


def _product_point(a, b):
    if a == 0 or b == 0:
        return 0
    return None if a is None or b is None else _point(a * b, _GRID)


def _root_point(a):
    if a is None:
        return None
    root = math.isqrt(a * _GRID)
    return root if root * root == a * _GRID else None


@dataclass(frozen=True, slots=True)
class Certified:
    """A binary64 observation and independent proof endpoints for the same branch."""

    score: float
    lo: Decimal
    hi: Decimal
    _point: int | None = field(default=_UNSET, repr=False)

    def __post_init__(self):
        _require(_normal(self.score) or (type(self.score) is float and self.score == 0),
                 "arithmetic.score")
        _require(type(self.lo) is Decimal and type(self.hi) is Decimal
                 and self.lo.is_finite() and self.hi.is_finite() and self.lo <= self.hi,
                 "arithmetic.interval")
        # A caller-supplied interval is an independent input. Internal cuts
        # always pass the original point state, even for an expanded [1,1].
        if self._point is _UNSET:
            p = None
            if self.lo == self.hi and self.lo == Decimal.from_float(self.score):
                n, d = self.score.as_integer_ratio()
                p = _point(n * _GRID, d)
            object.__setattr__(self, "_point", p)

    def native_zero(self):
        return self.score == 0 and self._point == 0

    @classmethod
    def exact(cls, value, *, divisor=1):
        _require(type(value) in (int, Fraction), "input.scalar")
        _require(type(divisor) is int and divisor in (1, 3), "input.divisor")
        if divisor == 3:
            value = Fraction(value, divisor)
        score = float(value)
        _require(score != 0 or value == 0, "input.underflow")
        num, den = value.numerator, value.denominator
        # Value::rational returns an exact binary input on equality.
        # Otherwise its reciprocal of three has nonzero grid width.
        point = _point(num * _GRID, den)
        if divisor == 3 and value != Fraction.from_float(score):
            point = None
        return cls(score, _DOWN.divide(num, den), _UP.divide(num, den), point)

    def __neg__(self):
        score = 0.0 if self.native_zero() else -self.score
        point = None if self._point is None else -self._point
        return Certified(score, self.hi.copy_negate(), self.lo.copy_negate(), point)

    def __add__(self, other):
        # Preserve the compiled zero shortcuts on the score path. Even adding
        # zero must round a 288-place checkpoint outwards on the decimal path.
        if self.native_zero():
            score = other.score
        elif other.native_zero():
            score = self.score
        else:
            score = (self.score + other.score) or 0.0
        return Certified(score, _DOWN.add(self.lo, other.lo), _UP.add(self.hi, other.hi),
                         _sum_point(self._point, other._point))

    def __sub__(self, other):
        return self + (-other)

    def __mul__(self, other):
        # A padded grid zero still contributes its full decimal width.
        if self == _ZERO or other == _ZERO:
            return _ZERO
        score = self.score * other.score
        _require(score != 0 or self.score == 0 or other.score == 0, "multiply.underflow")
        return self._product(other.lo, other.hi, score, other._point)

    def _product(self, a, b, score, point):
        corners = ((self.lo, a), (self.lo, b), (self.hi, a), (self.hi, b))
        return Certified(score or 0.0, min(_DOWN.multiply(*p) for p in corners),
                         max(_UP.multiply(*p) for p in corners),
                         _product_point(self._point, point))

    def __truediv__(self, other):
        _require(other.score > 0 and other.lo > 0, "divide.positive")
        score = self.score / other.score
        _require(score != 0 or self.score == 0, "divide.underflow")
        # Rust rounds the reciprocal to the grid before multiplying.
        reciprocal = None
        if not self.native_zero() and other._point is not None:
            _require(other._point > 0, "divide.grid")
            reciprocal = _point(_GRID * _GRID, other._point)
        return self._product(_DOWN.divide(1, other.hi), _UP.divide(1, other.lo),
                             score, reciprocal)

    def root(self):
        _require(self.lo >= 0 and self.score >= 0, "root.negative")
        return Certified(math.sqrt(self.score), *_roots(self.lo, self.hi),
                         _root_point(self._point))

    def pair(self):
        return [str(self.lo), str(self.hi)]

    def observed(self):
        """Only for final reporting. Never substitute this hull for a proof cut."""
        f = Decimal.from_float(self.score)
        return [str(min(self.lo, f)), str(max(self.hi, f))]


_ZERO, _ONE, _TWO = map(Certified.exact, (0, 1, 2))


def _roots(low, high):
    # Decimal sqrt always rounds to nearest. Step out even for a perfect square.
    return (_DOWN.next_minus(_DOWN.sqrt(low)) if low else Decimal(0),
            _UP.next_plus(_UP.sqrt(high)) if high else Decimal(0))


def _norm(entries):
    scale, weight = 0.0, 1.0
    lower = upper = Decimal(0)
    point = 0
    for x in entries:
        if x == _ZERO:
            continue
        point = _sum_point(point, _product_point(x._point, x._point))
        left, right = x.lo.copy_abs(), x.hi.copy_abs()
        near = Decimal(0) if x.lo <= 0 <= x.hi else min(left, right)
        far = max(left, right)
        lower = _DOWN.add(lower, _DOWN.multiply(near, near))
        upper = _UP.add(upper, _UP.multiply(far, far))
        a = abs(x.score)
        if a:
            t = min(a, scale) / max(a, scale)
            square = t * t
            _require(not scale or _normal(square), "norm.underflow")
            if a > scale:
                weight, scale = 1.0 + weight * square, a
            else:
                weight += square
    return Certified(scale * math.sqrt(weight), *_roots(lower, upper), _root_point(point))


def dot(left, right):
    total = _ZERO
    for a, b in zip(left, right, strict=True):
        total = total + a * b
    return total


def _reflect(vector, start, v, tau):
    multiplier = tau * dot(v, vector[start:])
    for i, entry in enumerate(v, start):
        vector[i] = vector[i] - multiplier * entry


def _binary_endpoint(x, up):
    """Reconstruct the native display bound, solely for the outer decision."""
    f = float(x)
    observed = Decimal.from_float(f)
    if (up and observed < x) or (not up and observed > x):
        f = math.nextafter(f, math.inf if up else -math.inf)
    return Decimal.from_float(f)


def _decision(metrics):
    low, high = metrics["kappa_F"]
    ratios = [v for k, v in metrics.items() if k != "kappa_F"]
    limit = Decimal("1e-10")
    if low <= 10**8 < high or any(a < limit <= b for a, b in ratios):
        return "BoundaryQRDecisionUnresolved"
    if any(b < limit for _, b in ratios):
        return "rank-ratio"
    return "condition" if low > 10**8 else "admissible"


class _Witness:
    def __init__(self, data):
        self.cuts, self.metrics = data["cuts"], data["metrics"]
        _require(type(self.cuts) is dict and type(self.metrics) is dict, "wire.tables")
        self.proof = {}
        self.native = {}
        self.reported = {}

    @staticmethod
    def _take(table, key, value):
        _require(key in table, "missing:" + key)
        bits, low, high = _list(table.pop(key), 3, "shape:" + key)
        _require(bits == _bits(value.score), "score:" + key)
        a, b = _endpoint(low), _endpoint(high)
        _require(a <= b, "order:" + key)
        _require(a <= value.hi and value.lo <= b, "disjoint:" + key)
        if value.score == 0:
            if value._point is None:
                _require(a < b, "zero:" + key)
            else:
                _require(a == b and Fraction(a) == Fraction(value._point, _GRID),
                         "zero:" + key)
        return value.score, a, b

    def cut(self, key, value, *, positive=False):
        score, low, high = self._take(self.cuts, key, value)
        submitted = Certified(score, min(low, value.lo), max(high, value.hi), value._point)
        if positive:
            _require(submitted.score > 0 and submitted.lo > 0, "positive:" + key)
        self.proof[key] = submitted.pair()
        return submitted

    def metric(self, key, value):
        _, a, b = self._take(self.metrics, key, value)
        _require(a >= 0 and value.lo >= 0 and value.score > 0, "metric:" + key)
        f = Decimal.from_float(value.score)
        low = min(f, _binary_endpoint(a, False))
        high = max(f, _binary_endpoint(b, True))
        self.native[key] = low, high
        self.reported[key] = min(low, value.lo), max(high, value.hi)
        return list(map(str, self.reported[key]))

    def finish(self, verdict):
        _require(not self.cuts, "cuts.extra")
        _require(not self.metrics, "metrics.extra")
        _require(verdict == _decision(self.native), "verdict.native")
        _require(verdict == _decision(self.reported), "verdict.proof")


def _metrics(witness, r):
    # R's submitted scores are exactly the observed matrix. Replaying all score
    # operations on these same entries gives the rounded-R metrics as well.
    n = len(r)
    inverse = [[_ZERO] * n for _ in range(n)]
    for j in range(n):
        for i in range(n - 1, -1, -1):
            rhs = _ONE if i == j else _ZERO
            rest = dot(r[i][i + 1:], (inverse[k][j] for k in range(i + 1, n)))
            inverse[i][j] = witness.cut(f"inv.{i}.{j}", (rhs - rest) / r[i][i])

    def frobenius(key, matrix):
        values = (x for column in zip(*matrix) for x in column)
        return witness.cut(key, _norm(values), positive=True)

    condition = frobenius("norm.R", r) * frobenius("norm.inv", inverse)
    kappa = witness.metric("kappa_F", condition)
    rho = [witness.metric(f"rho.{i}", row[i] / r[0][0]) for i, row in enumerate(r)]
    return kappa, rho


def _step_scores(raw, ids, i, tails):
    rows = _list(raw, len(tails), "scores.count")
    converted = []
    for j, (pair, length) in enumerate(zip(rows, tails), i):
        identity, bits = _list(pair, 2, "scores.pair")
        _require(type(identity) is int and identity == ids[j], "scores.id")
        _require(bits == _bits(length.score), "scores.bits")
        converted.append([identity, length.score.hex()])
    return converted


def _factor(data, complete, ids, columns):
    m, n = len(columns[0]), len(columns)
    witness = _Witness(data)
    steps = _list(data["scores"], n, "scores.steps")
    sizes = []
    for j, column in enumerate(columns):
        size = witness.cut(f"size.{j}", _norm(column), positive=True)
        sizes.append(size)
        columns[j] = [witness.cut(f"unit.{j}.{i}", x / size) for i, x in enumerate(column)]

    rows = []
    if complete:
        for i in range(m):
            row = [_ZERO] * m
            row[i] = _ONE
            rows.append(row)
    scores, signs = [], []
    for i in range(n):
        tails = [_norm(c[i:]) for c in columns[i:]]
        scores.append(_step_scores(steps[i], ids, i, tails))
        winner = min(range(i, n), key=lambda j: (-tails[j - i].score, ids[j]))
        length = witness.cut(f"tail.{i}", tails[winner - i], positive=True)
        ids[i], ids[winner] = ids[winner], ids[i]
        columns[i], columns[winner] = columns[winner], columns[i]
        v = columns[i][i:]
        sign = -1 if v[0].score >= 0 else 1
        signs.append(sign)
        beta = -length if sign < 0 else length
        v[0] = v[0] - beta
        vv = witness.cut(f"vv.{i}", dot(v, v), positive=True)
        tau = witness.cut(f"tau.{i}", _TWO / vv, positive=True)
        for col in columns[i + 1:]:
            _reflect(col, i, v, tau)
        for row in rows:
            _reflect(row, i, v, tau)
        columns[i][i] = beta

    _integers(data["pivots"], ids, "pivots")
    _integers(data["beta_signs"], signs, "beta_signs")
    r = [[_ZERO] * n for _ in range(n)]
    for i, sign in enumerate(signs):
        for j in range(i, n):
            entry = columns[j][i]
            r[i][j] = witness.cut(f"R.{i}.{j}", -entry if sign < 0 else entry, positive=i == j)
    out = dict(pivots=ids, scores=scores, beta_signs=signs, verdict=data["verdict"],
               R=[[x.score for x in row] for row in r], proof=witness.proof)
    null_signs, z = [], []
    if complete:
        z = [[] for _ in rows]
        for j in range(n, m):
            peak = max(range(m), key=lambda i: abs(rows[i][j].score))
            sign = -1 if rows[peak][j].score < 0 else 1
            null_signs.append(sign)
            for i, row in enumerate(rows):
                entry = -row[j] if sign < 0 else row[j]
                z[i].append(witness.cut(f"Z.{i}.{j - n}", entry))
        out.update(null_signs=null_signs, Z=[[x.score for x in row] for row in z])
    else:
        out.update(scales=[s.score for s in sizes], scale_bounds=[s.observed() for s in sizes])
    _integers(data["null_signs"], null_signs, "null_signs")
    out["kappa_F"], out["rho"] = _metrics(witness, r)
    witness.finish(data["verdict"])
    return out, z


def _package(raw, kind, ids, columns):
    """Keep the live completion with its proof widths and independent grid state."""
    data = _decode(raw)
    _require(kind in ("constraints", "reduced") and data["kind"] == kind, "kind")
    complete = kind == "constraints"
    ids = list(ids)
    n = len(ids)
    _require(1 <= n <= 30 and all(type(i) is int and 0 <= i < 2**64 for i in ids)
             and len(set(ids)) == n, "input.ids")
    _integers(data["ids"], ids, "ids")
    columns = [list(c) for c in columns]
    _require(len(columns) == n, "input.columns")
    m = len(columns[0])
    _require(n <= m <= (30 if complete else 768) and all(len(c) == m for c in columns),
             "input.rows")
    try:
        values = [[x if type(x) is Certified else Certified.exact(x) for x in col]
                  for col in columns]
        return _factor(data, complete, ids, values)
    except ArithmeticError as exc:
        raise Rejected("arithmetic.range") from exc


def package(raw: bytes, kind: str, ids, columns) -> dict:
    """Return one comparison factor, including proof. Inputs are in original column order."""
    audit, _ = _package(raw, kind, ids, columns)
    return audit


def _dyadic(value, label):
    _require(type(value) in (int, Fraction)
             and (value.denominator & (value.denominator - 1)) == 0, label)
    return value


def _weighted(constraint_raw, reduced_raw, raw_l, retained, observations, components, divisor):
    _require(type(components) is int and components in (1, 3), "weighted.components")
    _require(type(divisor) is int and divisor in (1, 3), "weighted.divisor")
    rows = list(observations)
    _require(0 < len(rows) <= 256, "weighted.capacity")
    by_owner = {}
    for item in rows:
        _require(type(item) in (list, tuple) and len(item) == 3, "weighted.observation")
        owner, row, squared = item
        _require(type(owner) is int and 0 <= owner < 2**128 and owner not in by_owner,
                 "weighted.owner")
        _require(type(row) in (list, tuple) and row, "weighted.row")
        _require(type(squared) in (int, Fraction) and 0 < squared <= 1, "weighted.weight")
        t = _dyadic(Fraction(1, squared), "weighted.denominator")
        by_owner[owner] = (row, t)

    width = len(rows[0][1])
    p = width * components
    _require((components, width, divisor) in ((1, 10, 1), (3, 10, 1), (1, 20, 3)),
             "weighted.basis")

    def check_row(row, length):
        _require(type(row) in (tuple, list) and len(row) == length, "weighted.shape")
        for x in row:
            _dyadic(x, "weighted.coefficient")

    def coefficients(row):
        return [Certified.exact(x, divisor=divisor) for x in row]

    for row, _ in by_owner.values():
        check_row(row, width)
        _require(row[0] == divisor, "weighted.intercept")

    raw_l, ids = list(raw_l), list(retained)
    for row in raw_l:
        check_row(row, p)
    _require(all(type(i) is int and 0 <= i < len(raw_l) for i in ids)
             and ids == sorted(set(ids)), "weighted.retained")
    _require(bool(ids) == (constraint_raw is not None), "weighted.constraint")
    _require(bool(ids) or not raw_l, "weighted.missing-retained")
    d = p - len(ids)
    _require(d > 0, "weighted.zero-space")
    _require(len(by_owner) * components >= d + 2 * components, "weighted.surplus")
    if ids:
        cols = [coefficients(raw_l[i]) for i in ids]
        constraint, z = _package(constraint_raw, "constraints", ids, cols)
        if constraint["verdict"] != "admissible":
            _require(reduced_raw is None, "weighted.failed-constraint")
            return dict(constraint=constraint, verdict=constraint["verdict"])
    else:
        constraint = None
        z = [[_ONE if i == j else _ZERO for j in range(p)] for i in range(p)]

    _require(type(reduced_raw) is bytes, "weighted.reduced")
    # Only an admitted constraint reaches reduced arithmetic. Sort the
    # owner with its design row and weight before blocking by channel.
    design = []
    for owner in sorted(by_owner):
        row, t = by_owner[owner]
        weight = (_ONE / Certified.exact(t).root()).root()
        design.append((coefficients(row), weight))
    columns = [[] for _ in range(d)]
    completion = list(zip(*z, strict=True))
    for channel in range(components):
        offset = channel * width
        for entries, weight in design:
            row = [_ZERO] * p
            row[offset:offset + width] = entries
            for col, basis in zip(columns, completion, strict=True):
                col.append(weight * dot(row, basis))
    fit, _ = _package(reduced_raw, "reduced", range(d), columns)
    return dict(constraint=constraint, fit=fit, verdict=fit["verdict"])


def package_weighted(constraint_raw, reduced_raw, *, raw_l, retained, observations,
                     components=1, divisor=1):
    """Replay one rank-qualified attempt, returning the frozen trial.audit object.

    raw_l contains all unnormalized constraint numerator rows. retained
    selects independent rows by original ID. Each observation is an integer
    owner ID, a scalar design numerator row and an exact squared weight.
    Both matrices share the Rust design divisor. Only int and Fraction
    inputs are accepted. Use None for an absent factor.
    """
    try:
        return _weighted(constraint_raw, reduced_raw, raw_l, retained, observations,
                         components, divisor)
    except ArithmeticError as exc:
        raise Rejected("arithmetic.range") from exc
