"""Independently check the full periodic clock when exactly one site moves."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
import gzip
import hashlib
from itertools import product
import json
from math import isqrt
from pathlib import Path

import galaxy_geometry3_general_reference as reference
from review_certified_refinements import (
    digesting_reader, face_key, read_initial_clock, read_schedules, read_windows,
)
from review_contact_path import dot, plus, require, rounded, minus, word_number


IMAGES = tuple(product((-1, 0, 1), repeat=3))
DIAMETER_SQUARED = F(3, 16)


def sign(value):
    return (value > 0) - (value < 0)


@dataclass(frozen=True)
class QuadraticRoot:
    """One root of an irreducible monic quadratic over the rationals."""

    b: F
    c: F
    direction: int

    def compare(self, point):
        x = 2 * point + self.b
        discriminant = self.b**2 - 4 * self.c
        if self.direction == 1:
            return 1 if x < 0 else sign(discriminant - x*x)
        return -1 if x > 0 else sign(x*x - discriminant)


def compare(root, point):
    return root.compare(point) if isinstance(root, QuadraticRoot) else sign(root - point)


def interior_roots(poly):
    b, c = poly
    d = b*b - 4*c
    if d < 0:
        return ()
    n, m = isqrt(d.numerator), isqrt(d.denominator)
    if n*n == d.numerator and m*m == d.denominator:
        delta = F(n, m)
        candidates = ((-b-delta)/2, (-b+delta)/2)
    else:
        candidates = (QuadraticRoot(b, c, -1), QuadraticRoot(b, c, 1))
    return tuple(root for root in candidates if compare(root, F(0)) > 0 and compare(root, F(1)) < 0)


@lru_cache(maxsize=16384)
def isolate(root, bits):
    if isinstance(root, F):
        return root, root
    lower, upper = 0, 1 << bits
    while upper - lower > 1:
        middle = (lower + upper) // 2
        if root.compare(F(middle, 1 << bits)) > 0:
            lower = middle
        else:
            upper = middle
    return F(lower, 1 << bits), F(upper, 1 << bits)


def poly_sign(poly, root):
    b, c = poly
    if not isinstance(root, QuadraticRoot):
        return sign(root*root + b*root + c)
    slope = b - root.b
    offset = c - root.c
    return sign(slope) * root.compare(-offset / slope) if slope else sign(offset)


def components(polys, direction):
    roots = {F(0), F(1)}
    for poly in polys:
        roots.update(interior_roots(poly))
    for bits in (96, 192, 384):
        ordered = sorted(((isolate(root, bits), root) for root in roots), key=lambda row: row[0])
        if all(a[0][1] < b[0][0] for a, b in zip(ordered, ordered[1:])):
            break
    else:
        raise ValueError("unresolved distinct quadratic boundaries")

    def present(root):
        signs = [poly_sign(poly, root) for poly in polys]
        require(direction != 1 or any(signs), "moving plane coincides with a stationary facet")
        return any(direction * s > 0 for s in signs)

    ends = [present(root) for _, root in ordered]
    spans = []
    for i, ((a, left), (b, right)) in enumerate(zip(ordered, ordered[1:])):
        if not present((a[1] + b[0]) / 2):
            continue
        if spans and spans[-1][1] == left and ends[i]:
            start, _, at_start, _ = spans.pop()
            spans.append((start, right, at_start, ends[i + 1]))
        else:
            spans.append((left, right, ends[i], ends[i + 1]))
    return tuple(spans)


def nearby(relative, displacement):
    """All images whose path can reach the diameter of a covered cell."""
    square = dot(displacement, displacement)
    found = []
    for image in IMAGES:
        initial = plus(relative, image)
        t = min(F(1), max(F(0), -dot(initial, displacement) / square)) if square else F(0)
        closest = plus(initial, tuple(t*v for v in displacement))
        distance = dot(closest, closest)
        require(distance > 0, "site collision on the represented affine path")
        if distance <= DIAMETER_SQUARED:
            found.append((image, initial))
    require(len(found) <= 1, "single relevant moving image per stationary cell")
    return found[0] if found else None


def slack_polynomials(vertices, initial, displacement):
    square = dot(displacement, displacement)
    return [(2 * dot(displacement, minus(initial, vertex)) / square,
             (dot(initial, initial) - 2*dot(initial, vertex)) / square) for vertex in vertices]


def reference_components(literal, duration):
    generators = {site["id"].encode(): tuple(map(word_number, site["position"])) for site in literal["sites"]}
    motion = {site["id"].encode(): tuple(map(word_number, site["velocity"])) for site in literal["sites"]}
    moving = [owner for owner, velocity in motion.items() if any(velocity)]
    require(len(moving) == 1 and len(generators) == 69, "one moving site in the registered 69-site layout")
    peer, = moving
    start = generators.pop(peer)
    displacement = tuple(duration * v for v in motion[peer])
    travel = sum(map(abs, displacement))
    require(0 < travel < 1 and (1-travel)**2 > F(3, 4), "one possible moving image over the full interval")
    centers = set(product((F(1, 8), F(3, 8), F(5, 8), F(7, 8)), repeat=3))
    require(centers.issubset(generators.values()) and all(0 <= v < 1 for x in (*generators.values(), start) for v in x),
            "stationary quarter-grid cover and primary-chart seeds")
    paired = clipped_components(generators, {peer: (start, displacement)})
    return paired, generators, start, motion[peer]


def clipped_components(generators, paths):
    """Intersect each stationary cell with at most one moving image plane.

    The caller must certify the stationary quarter-grid cover, primary
    chart, travel bound and absence of direct moving-to-moving contacts.
    """
    denominator = max(v.denominator for point in generators.values() for v in point)
    points = {k: tuple(int(v*denominator) for v in point) for k, point in generators.items()}
    winding = dict.fromkeys(points, (0, 0, 0))
    paired = defaultdict(list)

    def add(key, spans, owner, vertices, direction, image=None):
        if spans:
            paired[key].append((spans, owner, vertices, direction, image))

    for owner in sorted(points):
        position = generators[owner]
        planes = reference.constraints(owner, points, (denominator,) * 3, winding)
        planes = [p for p in planes if p["other"] == owner or 16 * p["h"] <= 3 * denominator**2]
        vertices, faces, _ = reference.certified_surface(planes, denominator, reference.exact_vertices(planes))
        candidates = []
        for peer, (start, displacement) in paths.items():
            neighbour = nearby(minus(start, position), displacement)
            if neighbour:
                candidates.append((peer, displacement, neighbour))
        require(len(candidates) <= 1, "overlapping moving-site influence on a stationary cell")
        if candidates:
            peer, displacement, neighbour = candidates[0]
        else:
            neighbour = None
        for plane, polygon in faces:
            require(plane["other"] != owner, "stationary quarter-grid cover excludes self-image faces")
            facet = [vertices[j] for j in polygon]
            spans = (components(slack_polynomials(facet, neighbour[1], displacement), 1)
                     if neighbour else ((F(0), F(1), True, True),))
            add(plane["key"], spans, owner, facet, 1)
        if neighbour:
            image, initial = neighbour
            key, _ = reference.plane_key(owner, peer, image, {**winding, peer: (0, 0, 0)})
            add(key, components(slack_polynomials(vertices, initial, displacement), -1),
                owner, vertices, -1, image)
    for key, records in paired.items():
        require(len(records) == (1 if any(peer in key[:2] for peer in paths) else 2) and all(r[0] == records[0][0] for r in records),
                "reciprocal stationary-facet time components")
    return paired


def positive_at_rounded_witness(records, generators, start, velocity, elapsed):
    pose = tuple(rounded(x + rounded(v*elapsed)) for x, v in zip(start, velocity))
    require(all(abs(a-b) < F(1, 4) for a, b in zip(pose, start)), "represented witness stays inside image envelope")
    for _, owner, vertices, direction, expected_image in records:
        near = nearby(minus(pose, generators[owner]), (F(0),) * 3)
        if near is None:
            require(direction == 1, "moving-site face absent on represented witness")
        else:
            image, displacement = near
            require(direction == 1 or image == expected_image, "different actual moving-site image")
            square = dot(displacement, displacement)
            require(any(direction*(square - 2*dot(displacement, v)) > 0 for v in vertices),
                    "independently positive facet on represented witness")


def check_boundary(root, low, high, scale):
    a, b = F(low, scale), F(high, scale)
    if a == b:
        require(compare(root, a) == 0, "different exact face endpoint")
    else:
        require(compare(root, a) > 0 and compare(root, b) < 0, "face endpoint lies outside candidate enclosure")


def inspect(stream, literal, pins):
    digest = hashlib.sha256()
    line = digesting_reader(stream, digest)
    _, ticks, witnesses, by_face = read_initial_clock(line, literal, pins["initial_stdout"])
    duration = word_number(literal["dt"])
    witness_rows = []

    def remember():
        row = line()
        witness_rows.append(row.split())
        return row

    windows = read_windows(remember, by_face, ticks, duration)
    schedules = read_schedules(line, ticks, witnesses, windows)
    require(not line() and digest.hexdigest() == pins["stdout"], "whole original candidate clock")
    derived, generators, start, motion = reference_components(literal, duration)
    require(set(derived) == set(by_face),
            f"independent face census differs (missing {len(set(derived) - set(by_face))}, "
            f"extra {len(set(by_face) - set(derived))})")
    require(all(len(derived[face][0][0]) == len(times) for face, times in by_face.items()),
            "independent positive component counts")
    checked = []
    for row in witness_rows:
        key = face_key(row[1:6])
        component, bits, a, b, c, d = map(int, row[6:])
        lo, hi, starts, ends = derived[key][0][0][component]
        check_boundary(lo, a, b, 1 << bits)
        check_boundary(hi, c, d, 1 << bits)
        tick = by_face[key][component]
        exact_time = F(tick, ticks)
        elapsed = rounded(duration * exact_time)
        require(all(compare(lo, t) < 0 and compare(hi, t) > 0 for t in (exact_time, elapsed / duration)),
                "independent exact and rounded-time witness")
        positive_at_rounded_witness(derived[key], generators, start, motion, elapsed)
        checked.append(dict(face=[key[0].decode(), key[1].decode(), list(key[2])], component=component,
                            endpoints=[[str(x) for x in isolate(t, 96)] for t in (lo, hi)],
                            endpoint_positive=[starts, ends], tick=tick))
    return dict(schema="m2c-single-moving-site-clock-review-v1", origins=pins, schedules=schedules,
                faces=len(derived), components=checked, rounded_witnesses=len(checked), coverage_passed=True)


def control():
    rational = (F(-1), F(3, 16))
    a, b = F(1, 4), F(3, 4)
    require(components([rational, (F(-1), F(-1))], 1) == ((F(0), a, True, False), (b, F(1), False, True))
            and components([rational], -1) == ((a, b, False, False),), "rational births and deaths")
    tangent = (F(-1), F(1, 4))
    require(components([tangent], -1) == (), "tangent contact has no positive component")
    irrational = (F(-1), F(1, 8))
    lo, hi = interior_roots(irrational)
    require(compare(lo, a) < 0 and compare(hi, b) > 0
            and poly_sign(irrational, lo) == poly_sign(irrational, hi) == 0
            and poly_sign(rational, lo) == poly_sign(rational, hi) == 1,
            "independent algebraic ordering and root signs")
    require(nearby((F(0), F(0), F(9, 20)), (F(0), F(0), F(-1, 20)))[0] == (0, 0, 0),
            "moving image enters the covering diameter")
    return dict(passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    opts = parser.parse_args()
    if opts.control:
        result = control()
    else:
        pins = json.loads((opts.packet / "origins.json").read_bytes())
        selection = (opts.packet / "selection.json").read_bytes()
        require(hashlib.sha256(selection).hexdigest() == pins["selection_sha256"], "same original literal case")
        with gzip.open(opts.packet / "native.gz", "rb") as native:
            result = inspect(native, json.loads(selection)["literal"], pins)
    with opts.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
