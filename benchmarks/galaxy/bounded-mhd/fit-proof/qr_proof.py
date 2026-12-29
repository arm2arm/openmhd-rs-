"""Package one complete serial O2a/b Audit from bytes and independent inputs."""

from dataclasses import dataclass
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


@dataclass(frozen=True, slots=True)
class Certified:
    """A binary64 observation and independent proof endpoints for the same branch."""

    score: float
    lo: Decimal
    hi: Decimal

    def __post_init__(self):
        _require(_normal(self.score) or (type(self.score) is float and self.score == 0),
                 "arithmetic.score")
        _require(type(self.lo) is Decimal and type(self.hi) is Decimal
                 and self.lo.is_finite() and self.hi.is_finite() and self.lo <= self.hi,
                 "arithmetic.interval")

    @classmethod
    def exact(cls, value):
        _require(type(value) in (int, Fraction), "input.scalar")
        score = float(value)
        _require(score != 0 or value == 0, "input.underflow")
        num, den = value.numerator, value.denominator
        return cls(score, _DOWN.divide(num, den), _UP.divide(num, den))

    def __neg__(self):
        if self == _ZERO:
            return _ZERO
        return Certified(-self.score, self.hi.copy_negate(), self.lo.copy_negate())

    def __add__(self, other):
        # Preserve the compiled zero shortcuts on the score path. Even adding
        # zero must round a 288-place checkpoint outwards on the decimal path.
        if self == _ZERO:
            score = other.score
        elif other == _ZERO:
            score = self.score
        else:
            score = (self.score + other.score) or 0.0
        return Certified(score, _DOWN.add(self.lo, other.lo), _UP.add(self.hi, other.hi))

    def __sub__(self, other):
        return self + (-other)

    def __mul__(self, other):
        if self == _ZERO or other == _ZERO:
            return _ZERO
        score = self.score * other.score
        _require(score != 0 or self.score == 0 or other.score == 0, "multiply.underflow")
        return self._product(other.lo, other.hi, score)

    def _product(self, a, b, score):
        corners = ((self.lo, a), (self.lo, b), (self.hi, a), (self.hi, b))
        return Certified(score or 0.0, min(_DOWN.multiply(*p) for p in corners),
                         max(_UP.multiply(*p) for p in corners))

    def __truediv__(self, other):
        _require(other.score > 0 and other.lo > 0, "divide.positive")
        score = self.score / other.score
        _require(score != 0 or self.score == 0, "divide.underflow")
        return self._product(_DOWN.divide(1, other.hi), _UP.divide(1, other.lo), score)

    def root(self):
        _require(self.lo >= 0 and self.score >= 0, "root.negative")
        return Certified(math.sqrt(self.score), *_roots(self.lo, self.hi))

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
    for x in entries:
        if x == _ZERO:
            continue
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
    return Certified(scale * math.sqrt(weight), *_roots(lower, upper))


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
        a, b = _endpoint(low), _endpoint(high)
        _require(a <= b, "order:" + key)
        # Native negation maps exact zero to +0. The independent square-root
        # padding can leave a nonzero interval even at an exact grid zero.
        score = 0.0 if value.score == 0 and a == b == 0 else value.score
        _require(bits == _bits(score), "score:" + key)
        _require(a <= value.hi and value.lo <= b, "disjoint:" + key)
        return score, a, b

    def cut(self, key, value, *, positive=False):
        score, low, high = self._take(self.cuts, key, value)
        submitted = Certified(score, min(low, value.lo), max(high, value.hi))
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
    null_signs = []
    if complete:
        z = [[] for _ in rows]
        for j in range(n, m):
            peak = max(range(m), key=lambda i: abs(rows[i][j].score))
            sign = -1 if rows[peak][j].score < 0 else 1
            null_signs.append(sign)
            for i, row in enumerate(rows):
                entry = -row[j] if sign < 0 else row[j]
                z[i].append(witness.cut(f"Z.{i}.{j - n}", entry).score)
        out.update(null_signs=null_signs, Z=z)
    else:
        out.update(scales=[s.score for s in sizes], scale_bounds=[s.observed() for s in sizes])
    _integers(data["null_signs"], null_signs, "null_signs")
    out["kappa_F"], out["rho"] = _metrics(witness, r)
    witness.finish(data["verdict"])
    return out


def package(raw: bytes, kind: str, ids, columns) -> dict:
    """Return one comparison factor, including proof. Inputs are in original column order."""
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
