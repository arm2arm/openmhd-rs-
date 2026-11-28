"""Compare each certified time bin with independent Gaussian space/time quadrature."""

import math
from fractions import Fraction as F
from functools import partial

from review_face_flux import NAMES, dot, gauss, magnetic_rates, quadrature
from s20_reference import exact, minus, need, plus, solve


def cross(x, y):
    return tuple(
        x[(i + 1) % 3] * y[(i + 2) % 3] - x[(i + 2) % 3] * y[(i + 1) % 3]
        for i in range(3)
    )


class GaussianContact:
    """Intersect DE with two ABC planes by their line direction, in coordinates relative to O."""

    def __init__(self, literal, certificate):
        rows = [tuple(map(exact, s["position"])) for s in literal["sites"][:5]]
        d, e = rows[3:5]
        g = [minus(p, d) for p in rows[:3]]
        o = plus(d, solve(g, [sum(x * x for x in row) / 2 for row in g]))
        self.directions = [
            tuple(map(float, cross(g[(j + 1) % 3], g[(j + 2) % 3]))) for j in range(3)
        ]
        qa, qb, qc = map(F, certificate["predicate_coefficients"])
        mid = -qb / (2 * qa)
        roots = [tuple(map(F, r)) for r in certificate["root_s_bounds"]]
        rmid = (sum(roots[1]) - sum(roots[0])) / 4
        self.fmin = float(qc - qb**2 / (4 * qa))
        dt = exact(literal["dt"])
        w = tuple(map(exact, literal["sites"][4]["velocity"]))
        em = tuple(q + v * dt * mid for q, v in zip(e, w))
        self.dr = tuple(float(v * dt * rmid) for v in w)
        self.e0 = tuple(map(float, minus(em, o)))
        self.d0 = tuple(map(float, minus(em, d)))
        self.origin = tuple(map(float, o))
        self.velocity = tuple(map(float, w))
        self.mid_time = float(dt * mid)
        self.radius_time = float(dt * rmid)
        self.parameters = {
            k: float(exact(v)) for k, v in literal["field_parameters"].items()
        }

    def section(self, z):
        need(-1 <= z <= 1 and math.isfinite(z), "finite contact coordinate")
        e = [q + z * v for q, v in zip(self.e0, self.dr)]
        d = [q + z * v for q, v in zip(self.d0, self.dr)]
        norm = math.hypot(*d)
        normal = [q / norm for q in d]
        # G_i.(x-O)=G_j.(x-O)=0 and 2*d.(x-O)=fmin*(1-z²).
        # The common (1-z²) is left outside the cross product to resolve tiny contacts.
        unscaled = [
            tuple(self.fmin * v / (2 * dot(d, h)) for v in h) for h in self.directions
        ]
        a, b, c = unscaled
        cross_area = math.hypot(*cross(minus(b, a), minus(c, a))) / 2
        shape = (1 - z) * (1 + z)
        area = cross_area * shape * shape
        vertices = [tuple(shape * v for v in h) for h in unscaled]
        time = self.mid_time + z * self.radius_time

        def evaluate(offset):
            wn = dot(self.velocity, minus(e, offset)) / norm
            point = tuple(x + v for x, v in zip(self.origin, offset))
            return magnetic_rates(self.parameters, time, point, normal, wn)

        return area, vertices, evaluate

    def instant(self, z, order):
        area, vertices, evaluate = self.section(z)
        center = tuple(math.fsum(x) / 3 for x in zip(*vertices))
        centroid = evaluate(center)
        signed, absolute = quadrature(vertices, evaluate, order)
        fields = (*centroid, *map(abs, centroid), *signed, *map(abs, signed), *absolute)
        return (*[area * x for x in fields], area)


def integrate_bin(path, i, n, order):
    width = 2 / n
    left = -1 + i * width
    rows = [
        (weight * width * path.radius_time, path.instant(left + u * width, order))
        for u, weight in gauss(order)
    ]
    return [
        math.fsum(w * x for (w, _), x in zip(rows, col))
        for col in zip(*(v for _, v in rows))
    ]


def compare(literal, certificate, packet, pool=None):
    labels = [
        k + "/" + n
        for k in ("I_cent", "Jcent", "I_surface", "Jface", "Jsurf")
        for n in NAMES
    ] + ["Jarea"]
    need(
        packet["labels"] == labels
        and packet["pair"] == certificate["pair"]
        and packet["image"] == certificate["image"]
        and packet["input_sha256"]["literal"] == certificate["payload_sha256"],
        "original flux and path",
    )
    exponent = packet["binary_exponent"]
    unit = F(1, 1 << (-exponent))
    path = GaussianContact(literal, certificate)
    levels = []
    for level, (n, order) in zip(packet["levels"], ((32, 8), (64, 12), (128, 16))):
        need(
            (level["bins"], level["spatial_order"], level["time_subcells_per_bin"])
            == (n, order, order)
            and len(level["intervals"]) == n,
            "original registered time and space levels",
        )
        max_gap = {k: 0.0 for k in labels}
        worst_ratio = 0.0
        failures = []
        ledger = []
        ordered_map = map if pool is None else pool.map
        measurements = ordered_map(
            partial(integrate_bin, path, n=n, order=order), range(n)
        )
        for i, (words, physical) in enumerate(zip(level["intervals"], measurements)):
            need(len(words) == len(labels), "all bin channels")
            intervals = [(int(lo, 16) * unit, int(hi, 16) * unit) for lo, hi in words]
            need(
                all(lo <= hi for lo, hi in intervals) and intervals[-1][0] > 0,
                "positive bin exposure",
            )
            area = float(intervals[-1][1])
            characteristic = max(1.0, *[abs(value) / area for value in physical[:-1]])
            allowance = 512 * math.ulp(1.0) * characteristic * area
            need(
                all(math.isfinite(q) for q in physical) and allowance > 0,
                "finite Gaussian integrals",
            )
            for key, measured, (lo, hi) in zip(labels, physical, intervals):
                q = F.from_float(measured)
                delta = float(max(F(0), lo - q, q - hi))
                max_gap[key] = max(max_gap[key], delta / area)
                worst_ratio = max(worst_ratio, delta / allowance)
                if delta > allowance:
                    failures.append(
                        {"bin": i, "channel": key, "gap": delta, "allowance": allowance}
                    )
            ledger.append([q.hex() for q in physical])
        levels.append(
            {
                "bins": n,
                "space_time_gauss_order": order,
                "integrals_by_bin": ledger,
                "maximum_gap_per_area": max_gap,
                "maximum_allowance_ratio": worst_ratio,
                "failed": failures,
            }
        )
    need(len(levels) == len(packet["levels"]) == 3, "all three space/time quadratures")
    return {
        "schema": "s20-gaussian-space-time-bin-comparison-v1",
        "pair": packet["pair"],
        "image": packet["image"],
        "labels": labels,
        "levels": levels,
        "passed": all(not v["failed"] for v in levels),
    }
