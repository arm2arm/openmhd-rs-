"""Enclose the F02 volume-averaged curl by integrating A on the oriented cell boundary."""

import heapq
import itertools
import json
import math
import sys
from fractions import Fraction as F
from functools import lru_cache

if __package__:
    from ..alfven.fourier_cell import UNIT, cell_average, cross, dot, minus, outward
    from .compact_field import AMPLITUDE, box_energy, center, point, profile
    from .one_box import FLOW, centroid, vector
else:
    from compact_field import AMPLITUDE, box_energy, center, point, profile
    from fourier_cell import UNIT, cell_average, cross, dot, minus, outward
    from one_box import FLOW, centroid, vector


def sqrt_bounds(x):
    if x < 0:
        raise ValueError("negative squared distance")
    scaled = math.isqrt(x.numerator * UNIT**2 // x.denominator)
    lo = F(scaled, UNIT)
    return lo, lo if lo * lo == x else F(scaled + 1, UNIT)


def radius_bounds(vertices):
    """Squared distance to the nearest point of the (possibly projected) triangle."""
    maximum = max(dot(v, v) for v in vertices)
    edges = []
    for a, b in zip(vertices, (*vertices[1:], vertices[0])):
        e = minus(b, a)
        norm = dot(e, e)
        u = min(F(1), max(F(0), -dot(a, e) / norm)) if norm else F(0)
        closest = tuple(x + u * v for x, v in zip(a, e))
        edges.append(dot(closest, closest))
    a, b, c = vertices
    e, f = minus(b, a), minus(c, a)
    ee, ef, ff = dot(e, e), dot(e, f), dot(f, f)
    det = ee * ff - ef**2
    if det:
        ae, af = dot(a, e), dot(a, f)
        u, v = (ef * af - ff * ae) / det, (ef * ae - ee * af) / det
        if u >= 0 and v >= 0 and u + v <= 1:
            return dot(a, a) + u * ae + v * af, maximum
    return min(edges), maximum


@lru_cache(maxsize=1024)
def barycentric_mean(powers):
    i, j, k = powers
    return F(
        2 * math.factorial(i) * math.factorial(j) * math.factorial(k),
        math.factorial(i + j + k + 2),
    )


def quadratic_moments(vertices, offset, coefficient, degree):
    """Exact triangle means of powers of offset + coefficient*|x|²."""
    base = {}
    for i in range(3):
        for j in range(i, 3):
            powers = tuple(int(k == i) + int(k == j) for k in range(3))
            val = offset + coefficient * dot(vertices[i], vertices[j])
            base[powers] = val if i == j else 2 * val
    powers = {(0, 0, 0): F(1)}
    means = [F(1)]
    for _ in range(degree):
        nxt = {}
        for (a, b, c), p in powers.items():
            for (i, j, k), q in base.items():
                term = (a + i, b + j, c + k)
                nxt[term] = nxt.get(term, 0) + p * q
        powers = nxt
        means.append(sum(val * barycentric_mean(term) for term, val in powers.items()))
    return means


def scalar_band(vertices, kind, radius):
    low, high = radius_bounds(vertices)
    if low >= radius**2:
        return F(0), F(0)
    if kind == "sphere":
        if high <= radius**2:
            mean = AMPLITUDE * quadratic_moments(vertices, 1, -1 / radius**2, 4)[-1]
            return mean, mean

        def value(q):
            v = AMPLITUDE * max(0, 1 - q / radius**2) ** 4
            return v, v
    else:

        def value(q):
            lo, hi = sqrt_bounds(q)
            return AMPLITUDE * max(0, radius - hi), AMPLITUDE * max(0, radius - lo)

    if low == high:
        return value(low)
    # Both truncated profiles are convex functions of q=|x|². Jensen and
    # the secant over [low,high] also hold on triangles that cross the cutoff.
    average_q = (
        sum(dot(vertices[i], vertices[j]) for i in range(3) for j in range(i, 3)) / 6
    )
    lower = value(average_q)[0]
    upper = (
        (high - average_q) * value(low)[1] + (average_q - low) * value(high)[1]
    ) / (high - low)
    if kind != "sphere" and high <= radius**2 and high <= 3 * low:
        mid = (high + low) / 2
        spread = (high - low) / (high + low)
        moments = quadratic_moments(vertices, -1, 1 / mid, 4)
        polynomial = sum(
            c * x for c, x in zip((1, F(1, 2), F(-1, 8), F(1, 16), F(-5, 128)), moments)
        )
        # After degree four the absolute coefficients of sqrt(1+z) decrease.
        remainder = F(7, 256) * spread**5 / (1 - spread)
        a, b = sqrt_bounds(mid)
        lower = max(lower, AMPLITUDE * (radius - b * (polynomial + remainder)))
        upper = min(upper, AMPLITUDE * (radius - a * (polynomial - remainder)))
    if not 0 <= lower <= upper:
        raise ArithmeticError("inconsistent scalar potential enclosure")
    return lower, upper


def four_children(v):
    a, b, c = v
    ab, bc, ca = [
        tuple((x + y) / 2 for x, y in zip(p, q)) for p, q in ((a, b), (b, c), (c, a))
    ]
    return (a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)


def images(triangle, origin, axes, radius):
    ranges = []
    for i in axes:
        lo = min(p[i] for p in triangle) - origin[i]
        hi = max(p[i] for p in triangle) - origin[i]
        ranges.append(range(math.ceil(lo - radius), math.floor(hi + radius) + 1))
    for image in itertools.product(*ranges):
        yield tuple(
            tuple(p[i] - origin[i] - shift for i, shift in zip(axes, image))
            for p in triangle
        )


def volume_target(
    vertices, faces, time, kind, *, tolerance=F(1, 10**7), max_triangles=200_000
):
    """Bound each component of the cell-average B to a requested absolute width.

    The cell is a convex, closed, outward-oriented polyhedron in one unwrapped
    chart of the periodic unit cube. Return the actual widths or raise on budget.
    """
    v = [vector(p) for p in vertices]
    faces = [tuple(face) for face in faces]
    tolerance = F(tolerance)
    if tolerance <= F(8, UNIT) or type(max_triangles) is not int or max_triangles < 1:
        raise ValueError("unsupported reference precision or triangle budget")
    if v and any(max(p[i] for p in v) - min(p[i] for p in v) > 1 for i in range(3)):
        raise ValueError("cell spans more than one period")
    radius, axis, axes = profile(kind)
    origin = center(time)
    # The zero Fourier mode reuses the closed, planar, convex cell validator.
    volume = cell_average(v, faces, (0, 0, 0)).volume
    owner_center = centroid(v, faces, volume)
    lower, upper = [F(0)] * 3, [F(0)] * 3
    heap = []
    evaluated = 0

    def contribute(coeff, lo, hi, sign):
        for i, factor in enumerate(coeff):
            a, b = (lo, hi) if factor >= 0 else (hi, lo)
            lower[i] += sign * factor * a
            upper[i] += sign * factor * b

    def add(triangle, coeff):
        nonlocal evaluated
        if evaluated >= max_triangles:
            raise RuntimeError("compact-field reference triangle budget exhausted")
        evaluated += 1
        lo, hi = scalar_band(triangle, kind, radius)
        if hi > lo:
            # Keep a common denominator for adaptive (inexact) contributions.
            lo, hi = outward(lo, False), outward(hi, True)
        contribute(coeff, lo, hi, 1)
        if hi > lo:
            weight = (hi - lo) * max(map(abs, coeff))
            heapq.heappush(heap, (-weight, evaluated, triangle, coeff, lo, hi))

    for face in faces:
        for j in range(1, len(face) - 1):
            tri = (v[face[0]], v[face[j]], v[face[j + 1]])
            area2 = cross(minus(tri[1], tri[0]), minus(tri[2], tri[0]))
            coefficient = tuple(c / (2 * volume) for c in cross(area2, axis))
            if any(coefficient):
                for lifted in images(tri, origin, axes, radius):
                    add(lifted, coefficient)
    while max(b - a for a, b in zip(lower, upper)) > tolerance / 2:
        if not heap:
            raise ArithmeticError("unaccounted compact-field reference remainder")
        _, _, tri, coeff, lo, hi = heapq.heappop(heap)
        contribute(coeff, lo, hi, -1)
        child_coefficient = tuple(c / 4 for c in coeff)
        for child in four_children(tri):
            add(child, child_coefficient)
    nlo, nhi = sqrt_bounds(F(dot(axis, axis)))
    intervals = []
    for a, b in zip(lower, upper):
        ends = (a / nlo, a / nhi, b / nlo, b / nhi)
        lo, hi = outward(min(ends), False), outward(max(ends), True)
        if hi - lo > tolerance:
            raise ArithmeticError(
                "reference precision is insufficient at the requested scale"
            )
        intervals.append((lo, hi))
    return {
        "volume": volume,
        "centroid": owner_center,
        "point": point(owner_center, time, kind),
        "cell_average_b": tuple(intervals),
        "triangles_evaluated": evaluated,
    }


def reference(snapshot):
    """Evaluate one endpoint on the original periodic polyhedra and persistent IDs."""
    if snapshot["schema"] != "openmhd-f02-cells-v1":
        raise ValueError("unknown F02 input schema")
    time, kind = F(snapshot["time"]), snapshot["field"]
    center(time)
    energy = box_energy(kind)
    tolerance = F(snapshot.get("absolute_width", "1/10000000"))
    budget = snapshot.get("max_triangles_per_cell", 200_000)
    cells, ids = [], set()
    for cell in snapshot["cells"]:
        key = cell["id"]
        if not isinstance(key, str) or not key or key in ids:
            raise ValueError("expected distinct nonempty persistent IDs")
        ids.add(key)
        target = volume_target(
            cell["vertices"],
            cell["outward_faces"],
            time,
            kind,
            tolerance=tolerance,
            max_triangles=budget,
        )
        cells.append(
            {
                "id": key,
                "volume": str(target["volume"]),
                "centroid": list(map(str, target["centroid"])),
                "centroid_point": target["point"],
                "cell_average_b": [
                    list(map(str, interval)) for interval in target["cell_average_b"]
                ],
                "triangles_evaluated": target["triangles_evaluated"],
            }
        )
    if not cells:
        raise ValueError("empty endpoint")
    return {
        "schema": "openmhd-f02-volume-reference-v1",
        "field": kind,
        "time": str(time),
        "velocity": list(map(str, FLOW)),
        "absolute_width": str(tolerance),
        "exact_periodic_mean_b": ["0", "0", "0"],
        "continuum_box_magnetic_energy": list(map(str, energy)),
        "cells": cells,
    }


if __name__ == "__main__":
    json.dump(reference(json.load(sys.stdin)), sys.stdout, indent=2, allow_nan=False)
    sys.stdout.write("\n")
