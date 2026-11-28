"""Directed binary intervals for the analytic MHD flux on a moving S20 face."""

from fractions import Fraction as F
from functools import lru_cache
from math import isqrt

from s20_reference import exact, need

CHANNELS = (
    "sweep",
    "mass",
    "momentum_x",
    "momentum_y",
    "momentum_z",
    "energy",
    "induction_x",
    "induction_y",
    "induction_z",
)


def ceil_ratio(n, d):
    return -((-n) // d)


class Arithmetic:
    """Every endpoint is an integer in units of 2**(-bits)."""

    def __init__(self, digits):
        need(
            type(digits) is int and digits in (80, 160, 320),
            "registered decimal precision",
        )
        self.bits = 4 * digits
        self.unit = 1 << self.bits
        self.one = (self.unit, self.unit)
        self.zero = (0, 0)
        self.tau = self.bounds(*tau_bounds(self.bits))

    def bounds(self, lower, upper=None):
        lo = F(lower)
        hi = lo if upper is None else F(upper)
        need(lo <= hi, "ordered reference interval")
        return (
            lo.numerator * self.unit // lo.denominator,
            ceil_ratio(hi.numerator * self.unit, hi.denominator),
        )

    def fractions(self, box):
        return F(box[0], self.unit), F(box[1], self.unit)

    @staticmethod
    def add(a, b):
        return a[0] + b[0], a[1] + b[1]

    @staticmethod
    def sub(a, b):
        return a[0] - b[1], a[1] - b[0]

    @staticmethod
    def neg(a):
        return -a[1], -a[0]

    @staticmethod
    def sum(items):
        lo = hi = 0
        for a, b in items:
            lo += a
            hi += b
        return lo, hi

    @staticmethod
    def abs(a):
        lo, hi = a
        return (0 if lo <= 0 <= hi else min(abs(lo), abs(hi)), max(abs(lo), abs(hi)))

    @staticmethod
    def intersection(a, b):
        result = max(a[0], b[0]), min(a[1], b[1])
        need(result[0] <= result[1], "disjoint certified enclosures")
        return result

    @staticmethod
    def divide_int(a, positive):
        need(type(positive) is int and positive > 0, "positive integer divisor")
        return a[0] // positive, ceil_ratio(a[1], positive)

    def mul(self, a, b):
        products = a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]
        return min(products) >> self.bits, ceil_ratio(max(products), self.unit)

    def square(self, a):
        low, high = self.abs(a)
        return low * low >> self.bits, ceil_ratio(high * high, self.unit)

    def dot(self, a, b):
        need(len(a) == len(b) == 3, "three Cartesian components")
        return self.sum(self.mul(x, y) for x, y in zip(a, b))

    def fraction_sqrt(self, q):
        q = F(q)
        need(q >= 0, "nonnegative radicand")
        scaled = q.numerator * self.unit**2
        lo = isqrt(scaled // q.denominator)
        return lo, lo if lo * lo * q.denominator == scaled else lo + 1

    def restricted(self, box):
        return self.intersection(box, (-self.unit, self.unit))

    def sincos(self, turns):
        """Evaluate at a rational point after exact nearest-quarter reduction."""
        turns = F(turns)
        quarter = (4 * turns + F(1, 2)) // 1
        remainder = turns - F(quarter, 4)
        if remainder == 0:
            s, c = self.zero, self.one
        else:
            x = self.mul(self.tau, self.bounds(abs(remainder)))
            need(0 <= x[0] <= x[1] <= self.unit, "argument reduced to pi/4")
            square = self.square(x)

            def taylor(term, first):
                acc = term
                for k in range(1, self.bits + 1):
                    power = 2 * k + first
                    term = self.divide_int(self.mul(term, square), power * (power - 1))
                    if term[1] <= 2:
                        # The unadded alternating tail has the sign of this term.
                        return self.add(acc, (-term[1], 0) if k % 2 else (0, term[1]))
                    acc = self.sub(acc, term) if k % 2 else self.add(acc, term)
                raise ArithmeticError("Taylor remainder")

            s, c = taylor(x, 1), taylor(self.one, 0)
            if remainder < 0:
                s = self.neg(s)
        return ((s, c), (c, self.neg(s)), (self.neg(s), self.neg(c)), (self.neg(c), s))[
            quarter % 4
        ]


@lru_cache(maxsize=3)
def tau_bounds(bits):
    """Machin's identity with the first omitted alternating term at each arctangent."""
    tol = F(1, 1 << (bits + 10))

    def arctan(n):
        power = F(1, n)
        total = power
        for k in range(1, bits + 2):
            power *= F(-1, n * n)
            term = power / (2 * k + 1)
            if abs(term) < tol:
                return min(total, total + term), max(total, total + term)
            total += term
        raise ArithmeticError("arctangent remainder")

    a, b = arctan(5), arctan(239)
    return 32 * a[0] - 8 * b[1], 32 * a[1] - 8 * b[0]


class Phase:
    """Bound either trigonometric function over a box about one common slab centre."""

    def __init__(self, arithmetic, turns):
        self.a = arithmetic
        self.centre = sum(turns) // 2
        self.s, self.c = arithmetic.sincos(F(self.centre, arithmetic.unit))

    def evaluate(self, turns):
        a = self.a
        delta = a.mul(a.tau, a.sub(turns, (self.centre, self.centre)))
        error = ceil_ratio(a.square(delta)[1], 2)
        rem = (-error, error)
        return (
            a.restricted(a.add(a.add(self.s, a.mul(self.c, delta)), rem)),
            a.restricted(a.add(a.sub(self.c, a.mul(self.s, delta)), rem)),
        )


class Fields:
    """Evaluate |E-D| times the eight physical fluxes and signed swept-volume rate."""

    def __init__(self, arithmetic, words):
        self.a = arithmetic
        vals = {k: exact(w) for k, w in words.items()}
        need(
            vals["gamma"] > 1
            and vals["p"] > 0
            and vals["phi"] == 0
            and vals["rho0"] > sum(abs(vals["rho_" + k]) for k in "xyz"),
            "positive prescribed state",
        )
        self.velocity = [arithmetic.bounds(vals["v" + k]) for k in "xyz"]
        self.mean = [arithmetic.bounds(vals["b" + k]) for k in "xyz"]
        self.density_waves = [arithmetic.bounds(vals["rho_" + k]) for k in "xyz"]
        self.rho0 = arithmetic.bounds(vals["rho0"])
        self.pressure = arithmetic.bounds(vals["p"])
        self.internal = arithmetic.bounds(vals["p"] / (vals["gamma"] - 1))
        self.curl_factor = arithmetic.mul(
            arithmetic.tau, arithmetic.bounds(vals["potential_amplitude"])
        )
        self.half_speed_sq = arithmetic.bounds(
            sum(vals["v" + k] ** 2 for k in "xyz") / 2
        )

    def turns(self, x, time):
        need(len(x) == 3, "three spatial coordinates")
        return [
            self.a.sub(pos, self.a.mul(v, time)) for pos, v in zip(x, self.velocity)
        ]

    def phases(self, x, time):
        return [Phase(self.a, t) for t in self.turns(x, time)]

    def flux(self, x, time, displacement, moving_site, site_velocity, phases):
        a = self.a
        need(
            all(
                len(v) == 3
                for v in (x, displacement, moving_site, site_velocity, phases)
            ),
            "three spatial components",
        )
        sc = [p.evaluate(t) for p, t in zip(phases, self.turns(x, time))]
        density = a.add(
            self.rho0, a.dot(self.density_waves, (sc[0][0], sc[1][1], sc[2][0]))
        )
        b = [
            a.add(
                self.mean[i],
                a.mul(
                    self.curl_factor,
                    a.mul(sc[i][0], a.sub(sc[(i + 1) % 3][1], sc[(i + 2) % 3][1])),
                ),
            )
            for i in range(3)
        ]
        magnetic = a.divide_int(a.sum(a.square(v) for v in b), 2)
        total_pressure = a.add(self.pressure, magnetic)
        energy = a.sum((self.internal, a.mul(density, self.half_speed_sq), magnetic))
        norm_velocity = a.dot(self.velocity, displacement)
        norm_b = a.dot(b, displacement)
        # D is stationary. Differentiate |x-D|^2=|x-E|^2 at fixed face coordinates.
        sweep = a.dot(site_velocity, [a.sub(e, r) for e, r in zip(moving_site, x)])
        relative = a.sub(norm_velocity, sweep)
        mass = a.mul(density, relative)
        momentum = [
            a.sub(a.add(a.mul(mass, v), a.mul(total_pressure, n)), a.mul(norm_b, bj))
            for v, n, bj in zip(self.velocity, displacement, b)
        ]
        energy_flux = a.sub(
            a.add(a.mul(energy, relative), a.mul(total_pressure, norm_velocity)),
            a.mul(norm_b, a.dot(self.velocity, b)),
        )
        induction = [a.mul(relative, bj) for bj in b]
        return (sweep, mass, *momentum, energy_flux, *induction)
