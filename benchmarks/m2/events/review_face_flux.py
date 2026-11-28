"""Compare the directed triangle enclosures with independent floating-point Gaussian integration."""

import argparse
import json
import math
from fractions import Fraction as F
from functools import lru_cache
from pathlib import Path

from s20_reference import exact, need

NAMES = (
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


@lru_cache(maxsize=3)
def gauss(order):
    """Nodes and weights on [0,1] for the independently evaluated polynomial rule."""
    need(order in (8, 12, 16), "registered Gaussian quadrature")
    pairs = []
    for i in range(1, order // 2 + 1):
        x = math.cos(math.pi * (i - 0.25) / (order + 0.5))
        for _ in range(24):
            previous, current = 1.0, x
            for n in range(2, order + 1):
                previous, current = (
                    current,
                    ((2 * n - 1) * x * current - (n - 1) * previous) / n,
                )
            deriv = order * (previous - x * current) / (1 - x * x)
            update = current / deriv
            if abs(update) <= 2e-16:
                break
            x -= update
        else:
            raise ArithmeticError("Gaussian root convergence")
        weight = 1 / ((1 - x * x) * deriv * deriv)
        pairs.extend([((1 - x) / 2, weight), ((1 + x) / 2, weight)])
    return sorted(pairs)


def dot(a, b):
    return math.fsum(x * y for x, y in zip(a, b))


def magnetic_rates(parameters, t, x, normal, wn):
    f = parameters
    v = tuple(f["v" + k] for k in "xyz")
    phase = [math.tau * (p - velocity * t) for p, velocity in zip(x, v)]
    sx, sy, sz = map(math.sin, phase)
    cx, cy, cz = map(math.cos, phase)
    rho = math.fsum([f["rho0"], f["rho_x"] * sx, f["rho_y"] * cy, f["rho_z"] * sz])
    a = math.tau * f["potential_amplitude"]
    b = (
        f["bx"] + a * sx * (cy - cz),
        f["by"] + a * sy * (cz - cx),
        f["bz"] + a * sz * (cx - cy),
    )
    pt = f["p"] + dot(b, b) / 2
    e = f["p"] / (f["gamma"] - 1) + rho * dot(v, v) / 2 + dot(b, b) / 2
    vn = dot(v, normal)
    bn = dot(b, normal)
    # Evaluate the lab and mesh terms separately as in the physical specification.
    mom = [
        rho * vi * vn + pt * ni - bn * bi - wn * rho * vi
        for vi, ni, bi in zip(v, normal, b)
    ]
    energy = (e + pt) * vn - bn * dot(v, b) - wn * e
    induction = [vn * bi - bn * vi - wn * bi + bn * vi for vi, bi in zip(v, b)]
    return (wn, rho * vn - wn * rho, *mom, energy, *induction)


def quadrature(corners, evaluate, order):
    """Duffy map with Jacobian 2u normalized by triangle area."""
    a, b, c = corners
    signed = [[] for _ in NAMES]
    absolute = [[] for _ in NAMES]
    for u, wu in gauss(order):
        for v, wv in gauss(order):
            x = [
                (1 - u) * aa + u * ((1 - v) * bb + v * cc)
                for aa, bb, cc in zip(a, b, c)
            ]
            weight = 2 * u * wu * wv
            for i, value in enumerate(evaluate(x)):
                signed[i].append(weight * value)
                absolute[i].append(weight * abs(value))
    return tuple(map(math.fsum, signed)), tuple(map(math.fsum, absolute))


def check_polygon_area(area, bounds):
    lo, hi = map(F, bounds)
    tolerance = 32 * F.from_float(math.ulp(1.0))
    need(
        0 < lo <= hi
        and math.isfinite(area) and area > 0
        and lo * (1 - tolerance) <= F.from_float(area) <= hi * (1 + tolerance),
        "independent area from polygon offsets",
    )


def review(literal, certificate, computed):
    need(
        computed["channels"] == list(NAMES)
        and computed["pair"] == certificate["pair"]
        and computed["literal_sha256"] == certificate["payload_sha256"]
        and computed["decimal_digits"] == 80
        and computed["fractional_bits"] == 320
        and len(computed["records"]) == len(certificate["quantile_polygons"]) == 3,
        "surface reference identity",
    )
    parameters = {k: float(exact(w)) for k, w in literal["field_parameters"].items()}
    d, e = [tuple(map(exact, row["position"])) for row in literal["sites"][3:5]]
    velocity = tuple(map(exact, literal["sites"][4]["velocity"]))
    need(
        all(exact(w) == 0 for w in literal["sites"][3]["velocity"]),
        "canonical stationary owner",
    )
    worst = {}
    rows = []
    passed = True
    for record, polygon in zip(computed["records"], certificate["quantile_polygons"]):
        need(
            record["area"] == polygon["area"]
            and record["normalized_time"] == polygon["time_s"]
            and record["event_fraction"] == polygon["fraction_of_event"]
            and [v["order"] for v in record["levels"]] == [8, 12, 16],
            "original snapshot and quadrature ladder",
        )
        center = lambda bounds: sum(map(F, bounds)) / 2
        elapsed = exact(literal["dt"]) * center(polygon["time_s"])
        t = float(exact(literal["t0"]) + elapsed)
        site = [x + elapsed * v for x, v in zip(e, velocity)]
        separation = [float(x - y) for x, y in zip(site, d)]
        length = math.sqrt(dot(separation, separation))
        normal = [v / length for v in separation]
        verts = [[center(p) for p in q] for q in polygon["vertices"]]
        centroid = [sum(v[j] for v in verts) / 3 for j in range(3)]
        relative = [[float(x - c) for x, c in zip(v, centroid)] for v in verts]
        p0, p1, p2 = relative
        u = [b - a for a, b in zip(p0, p1)]
        v = [c - a for a, c in zip(p0, p2)]
        normal_area = [
            u[(i + 1) % 3] * v[(i + 2) % 3] - u[(i + 2) % 3] * v[(i + 1) % 3]
            for i in range(3)
        ]
        area = 0.5 * math.sqrt(dot(normal_area, normal_area))
        check_polygon_area(area, polygon["area"])
        off = [float(v - c) for v, c in zip(site, centroid)]

        def evaluate(dx, off=off, length=length, centroid=centroid, t=t, normal=normal):
            wn = (
                dot([float(q) for q in velocity], [a - x for a, x in zip(off, dx)])
                / length
            )
            x = [float(c) + delta for c, delta in zip(centroid, dx)]
            return magnetic_rates(parameters, t, x, normal, wn)

        cent = evaluate([0.0, 0.0, 0.0])
        levels = []
        for level in record["levels"]:
            order = level["order"]
            need(level["tiles"] == order**2, "whole surface refinement")
            signed, absolute = quadrature(relative, evaluate, order)
            checks = {
                "centroid_rate": (record["centroid_rate"], cent),
                "absolute_centroid_rate": (
                    record["absolute_centroid_rate"],
                    list(map(abs, cent)),
                ),
                "signed_surface_rate": (level["signed_surface_rate"], signed),
                "absolute_net_surface_rate": (
                    level["absolute_net_surface_rate"],
                    list(map(abs, signed)),
                ),
                "surface_absolute_rate": (level["surface_absolute_rate"], absolute),
            }
            errors = {}
            for measurement, (bounds, values) in checks.items():
                need(set(bounds) == set(NAMES), "complete flux channels")
                for label, value in zip(NAMES, values):
                    lo, hi = map(F, bounds[label])
                    need(lo <= hi, "ordered directed enclosure")
                    rate = F.from_float(area * value)
                    off_by = float(max(lo - rate, rate - hi, F(0))) / area
                    errors[measurement + "/" + label] = off_by
                    worst[label] = max(worst.get(label, 0.0), off_by)
            ceiling = (
                512
                * math.ulp(1.0)
                * max(1.0, *map(abs, cent), *map(abs, signed), *absolute)
            )
            failed = {key: value for key, value in errors.items() if value > ceiling}
            passed = passed and not failed
            levels.append(
                {
                    "gauss_order": order,
                    "maximum_outside_per_area": max(errors.values()),
                    "roundoff_allowance": ceiling,
                    "failures": failed,
                }
            )
        rows.append(
            {
                "fraction": record["event_fraction"],
                "measured_area": area,
                "comparisons": levels,
            }
        )
    return {
        "schema": "s20-instantaneous-surface-comparison-v1",
        "passed": passed,
        "records": rows,
        "maximum_outside_per_area": worst,
        "literal_sha256": certificate["payload_sha256"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("literal", "certificate", "surface", "result"):
        parser.add_argument(name, type=Path)
    opts = parser.parse_args()
    result = review(
        *[
            json.loads(p.read_bytes())
            for p in (opts.literal, opts.certificate, opts.surface)
        ]
    )
    opts.result.write_text(
        json.dumps(result, allow_nan=False, sort_keys=True, indent=2) + "\n"
    )
