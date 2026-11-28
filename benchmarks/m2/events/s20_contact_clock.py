"""Certified geometry of the nominated S20 triangle in contact-relative time."""

from fractions import Fraction as F

from s20_flux_interval import Arithmetic, ceil_ratio
from s20_reference import det, dot, exact, minus, need, oracle, plus, scale, solve


def reciprocal(a, positive):
    lo, hi = positive
    if lo <= 0:
        raise ArithmeticError("unresolved positive cone at this precision")
    return a.unit * a.unit // hi, ceil_ratio(a.unit * a.unit, lo)


class Contact:
    """The physical vertex offsets carry one factor (1-z²) and the area carries two."""

    def __init__(self, literal, certificate, digits):
        need(
            literal["periodic"]
            and exact(literal["t0"]) == 0
            and certificate == oracle(literal),
            "original all-competitor periodic contact",
        )
        a = self.arithmetic = Arithmetic(digits)
        self.literal = literal
        self.certificate = certificate
        vectors = [tuple(exact(x) for x in r["position"]) for r in literal["sites"][:5]]
        first, second, third, owner, moving = vectors
        velocity = tuple(exact(x) for x in literal["sites"][4]["velocity"])
        self.dt = exact(literal["dt"])
        displacement = scale(velocity, self.dt)
        rows = [minus(p, owner) for p in (first, second, third)]
        determinant = abs(det(rows))
        need(determinant > 0 and self.dt > 0, "resolved static side planes and time")
        self.origin = plus(owner, solve(rows, [dot(row, row) / 2 for row in rows]))
        self.columns = [
            solve(rows, tuple(F(i == j) for i in range(3))) for j in range(3)
        ]
        transpose = list(zip(*rows))
        self.coef = solve(transpose, minus(moving, owner))
        self.slope = solve(transpose, displacement)
        qa, qb, qc = map(F, certificate["predicate_coefficients"])
        self.mid = -qb / (2 * qa)
        self.minimum = qc - qb**2 / (4 * qa)
        need(
            qa == dot(displacement, displacement) and qa > 0 and self.minimum < 0,
            "positive leading coefficient and two roots",
        )
        q = -self.minimum / qa
        p, r = a.fractions(a.fraction_sqrt(q))
        birth, death = (tuple(map(F, pair)) for pair in certificate["root_s_bounds"])
        wl, wh = (
            max(p, death[0] - self.mid, self.mid - birth[1]),
            min(r, death[1] - self.mid, self.mid - birth[0]),
        )
        need(
            0 < wl <= wh
            and wl * wl <= q <= wh * wh
            and 0 < self.mid - wh < self.mid + wh < 1,
            "same two original algebraic roots",
        )
        if wh - wl > min(F(1, 10**10), 2 * wl / F(10**8)):
            raise ArithmeticError("unresolved event-relative root precision")
        self.radius = (wl, wh)
        self.scale = self.dt * self.minimum**2 / (8 * determinant)
        self.root_scale = a.bounds(2 * (wh - wl) * self.scale)
        self.time_scale = a.bounds(self.scale * wl, self.scale * wh)
        self.radius_box = a.bounds(wl, wh)
        self.origin_box = tuple(map(a.bounds, self.origin))
        self.columns_box = [tuple(map(a.bounds, col)) for col in self.columns]
        self.coef_box = tuple(map(a.bounds, self.coef))
        self.slope_box = tuple(map(a.bounds, self.slope))
        self.owner = tuple(map(a.bounds, owner))
        self.start = tuple(map(a.bounds, moving))
        self.velocity = tuple(map(a.bounds, velocity))
        self.displacement = tuple(map(a.bounds, displacement))
        self.dt_box, self.mid_box, self.half_minimum = map(
            a.bounds, (self.dt, self.mid, self.minimum / 2)
        )

    def chart(self, left, right):
        """Enclose the actual moving triangle throughout one normalized time interval."""
        need(-1 <= left <= right <= 1, "contact-relative slab inside [-1,1]")
        a = self.arithmetic
        z = a.bounds(left, right)
        s = a.add(self.mid_box, a.mul(self.radius_box, z))
        shape = a.sub(a.one, a.square(z))
        distance = a.mul(self.half_minimum, shape)
        vertices = []
        inverse_product = a.one
        for intercept, slope, col in zip(
            self.coef_box, self.slope_box, self.columns_box
        ):
            inverse = reciprocal(a, a.add(intercept, a.mul(slope, s)))
            inverse_product = a.mul(inverse_product, inverse)
            h = a.mul(distance, inverse)
            vertices.append(
                tuple(a.add(o, a.mul(h, c)) for o, c in zip(self.origin_box, col))
            )
        center = tuple(a.divide_int(a.sum(v[j] for v in vertices), 3) for j in range(3))
        position = tuple(
            a.add(x, a.mul(v, s)) for x, v in zip(self.start, self.displacement)
        )
        separation = tuple(a.sub(x, d) for x, d in zip(position, self.owner))
        return (
            a.mul(self.dt_box, s),
            vertices,
            center,
            position,
            separation,
            inverse_product,
        )

    def outside(self):
        lo, hi = self.radius
        return {
            "provably_absent": [["0", str(self.mid - hi)], [str(self.mid + hi), "1"]],
            "birth": [str(self.mid - hi), str(self.mid - lo)],
            "death": [str(self.mid + lo), str(self.mid + hi)],
            "positive_width_lower": str(2 * lo),
        }
