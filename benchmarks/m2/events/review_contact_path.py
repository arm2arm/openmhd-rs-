"""Compare exact target/rounded-cloud vertices and actual backend metrics for the 69-site DE contact."""

import argparse
import gzip
import hashlib
import itertools
import json
import math
import struct
from fractions import Fraction as F
from pathlib import Path

AXES = range(3)
DEN = 1 << 48
GRID = 1 << 20
CLOCK_MODES = ("uniform", "witness", "contact-refined")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def word_number(word):
    require(len(word) == 16, "binary64 width")
    return F.from_float(struct.unpack(">d", bytes.fromhex(word))[0])


def rounded(x):
    return F.from_float(float(x))


def sampling_code(pins):
    witness = pins["witness"]
    require(type(witness) is bool, "explicit witness selection")
    mode = pins.get("clock_mode", "witness" if witness else "uniform")
    require(mode in CLOCK_MODES and witness == (mode != "uniform"), "requested clock mode")
    return CLOCK_MODES.index(mode)


def extra_ticks(bits, level, witness, birth_lower, death_upper, sampling):
    """Reconstruct compulsory knots beyond the regular grid using the root bounds."""
    require(8 <= level <= bits <= 20 and sampling in (0, 1, 2), "legal clock")
    grid = 1 << bits
    require(0 <= birth_lower < F(witness, grid) < death_upper <= 1, "interior clock")
    regular = 1 << (bits - level)
    knots = {witness} if sampling else set()
    if sampling == 2:
        left = math.floor(grid * birth_lower)
        right = math.ceil(grid * death_upper)
        bins = 32 * 2 ** (level - 8)
        stride = regular
        while stride > 1 and bins * stride > right - left:
            stride //= 2
        knots.update((left, right))
        first = left + (-left % stride)
        knots.update(range(first, right, stride))
    return sorted(k for k in knots if k % regular)


def plus(a, b):
    return tuple(x + y for x, y in zip(a, b))


def minus(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum((x * y for x, y in zip(a, b)), F(0))


def cross(a, b):
    return tuple(
        a[(k + 1) % 3] * b[(k + 2) % 3] - a[(k + 2) % 3] * b[(k + 1) % 3] for k in AXES
    )


def solve(matrix, rhs):
    m = list(zip(*matrix))
    den = dot(m[0], cross(m[1], m[2]))
    require(den != 0, "stationary core rank")
    return tuple(dot(rhs, cross(m[(k + 1) % 3], m[(k + 2) % 3])) / den for k in AXES)


def roots_and_knots(clock, p, v, dt):
    require(clock[:3] == ["CLOCK", "48", "20"] and len(clock) == 7, "native clock")
    a, b, c, d = map(int, clock[3:])
    require(
        0 < a <= b < c <= d < DEN and b - a <= 1 and d - c <= 1, "two interior roots"
    )
    matrix = [minus(x, p[3]) for x in p[:3]]
    centre = plus(p[3], solve(matrix, [dot(row, row) / 2 for row in matrix]))
    radius2 = dot(minus(centre, p[3]), minus(centre, p[3]))

    def sphere(n):
        e = tuple(x + F(n, DEN) * dt * y for x, y in zip(p[4], v[4]))
        return dot(minus(e, centre), minus(e, centre)) - radius2

    require(
        sphere(a) >= 0 >= sphere(b) and sphere(c) <= 0 <= sphere(d),
        "independent circumsphere roots",
    )

    def nearest(t):
        lower = t.numerator // t.denominator
        return lower + int(t - lower > F(1, 2))

    nodes = [0, (a - 1) * GRID // DEN]
    for q in [1, 2, 3]:
        lo = F(((4 - q) * a + q * c) * GRID, 4 * DEN)
        hi = F(((4 - q) * b + q * d) * GRID, 4 * DEN)
        node = nearest(lo)
        require(
            node == nearest(hi) and F(b, DEN) < F(node, GRID) < F(c, DEN),
            "unique interior clock",
        )
        nodes.append(node)
    nodes.extend([d * GRID // DEN + 1, GRID])
    require(nodes == sorted(set(nodes)) and len(nodes) == 7, "seven ordered stages")
    return nodes


def reference(points, periodic):
    abc, owner, neighbour = points[:3], points[3], points[4]
    rows = [minus(x, owner) for x in abc]
    centre = plus(owner, solve(rows, [dot(r, r) / 2 for r in rows]))
    diff = minus(neighbour, owner)
    alpha = solve(list(zip(*rows)), diff)
    require(min(alpha) > 0, "DE axis lies inside the ABC cone")
    r = minus(centre, owner)
    re = minus(centre, neighbour)
    gap = dot(re, re) - dot(r, r)
    require(gap != 0, "registered clock unexpectedly hits a point contact")
    if gap > 0:
        return []
    vertices = []
    for k in AXES:
        z = [F(0)] * 3
        z[k] = gap / (2 * alpha[k])
        x = plus(centre, solve(rows, z))
        require(all(0 < t < 1 for t in x), "triangle strictly inside unit box")
        owner2 = dot(minus(x, owner), minus(x, owner))
        for j, site in enumerate(points):
            displacement = minus(x, site)
            if periodic:
                displacement = tuple(y - ((y + F(1, 2)) // 1) for y in displacement)
            slack = dot(displacement, displacement) - owner2
            require(
                slack >= 0 and ((j in (3, 4) or (j < 3 and j != k)) == (slack == 0)),
                "exact all-site clearance",
            )
        vertices.append(x)
    require(
        dot(
            cross(minus(vertices[1], vertices[0]), minus(vertices[2], vertices[0])),
            diff,
        )
        != 0,
        "positive triangle",
    )
    return vertices


class Lines:
    def __init__(self, raw):
        self.rows = iter(raw.decode("ascii").splitlines())

    def row(self, prefix):
        fields = next(self.rows, "").split()
        require(fields and fields[0] == prefix, "expected " + prefix)
        return fields

    def done(self):
        require(next(self.rows, None) is None, "trailing native record")


def component(token):
    sign, exp, magnitude = token.split(":")
    sign, exp = int(sign), int(exp)
    require(len(magnitude) <= 8192 and -100_000 < exp < 100_000, "bounded dyadic")
    n = int(magnitude, 16)
    if not n:
        require((sign, exp, magnitude) == (0, 0, "0"), "canonical zero")
    else:
        require(
            sign in [-1, 1] and n % 2 == 1 and format(n, "x") == magnitude,
            "normalized exact dyadic",
        )
    return F(sign * n) * F(2) ** exp


def exact_face(lines, mode, id_, site):
    row = lines.row(mode)
    require(
        len(row) == 3 and row[1] == id_ and 0 <= int(row[2]) <= 256,
        "returned owner/count",
    )
    result = []
    for _ in range(int(row[2])):
        row = lines.row("V")
        require(len(row) == 5, "homogeneous vertex")
        x, y, z, h = map(component, row[1:])
        require(h > 0, "positive homogeneous denominator")
        result.append(plus(site, (x / h, y / h, z / h)))
    return result


def positive_orientation(world, direction):
    return (
        dot(cross(minus(world[1], world[0]), minus(world[2], world[0])), direction) > 0
    )


def sqrt_bounds(x):
    require(x > 0, "positive square")
    scale = 1 << 384
    n = math.isqrt(x.numerator * scale**2 // x.denominator)
    lo = F(n, scale)
    return (lo, lo) if lo**2 == x else (lo, F(n + 1, scale))


def metrics(lines, expected, points, ids, errors, maxima):
    header = lines.row("BACKEND")
    if header[1] == "ERROR":
        errors.append("backend rejected geometry: " + " ".join(header[2:]))
        return
    require(
        len(header) == 4
        and header[1] == "OK"
        and int(header[2]) == 69
        and int(header[3]) > 0,
        "complete geometry",
    )
    for i, j in [(3, 4), (4, 3)]:
        row = lines.row("METRIC")
        require(row[1] == ids[i], "backend incidence")
        n = int(row[2])
        require(
            0 <= n <= 256 and len(row) == (7 if n else 3), "backend polygon metadata"
        )
        world = []
        for _ in range(n):
            entry = lines.row("P")
            require(len(entry) == 4, "backend polygon coordinate")
            world.append(plus(points[i], tuple(map(word_number, entry[1:]))))
        if len(expected) != n:
            errors.append("backend facet vertex count")
            continue
        if not n:
            continue
        direction = minus(points[j], points[i])
        if not positive_orientation(world, direction):
            errors.append("backend vertex orientation")
        corner = min(
            max(abs(x - y) for p, q in zip(world, order) for x, y in zip(p, q))
            for order in itertools.permutations(expected)
        )
        area = word_number(row[3])
        actual_normal = tuple(map(word_number, row[4:7]))
        twice = cross(minus(expected[1], expected[0]), minus(expected[2], expected[0]))
        area2 = dot(twice, twice) / 4
        lo, hi = sqrt_bounds(dot(direction, direction))
        normal = max(
            max(abs(x - y / lo), abs(x - y / hi))
            for x, y in zip(actual_normal, direction)
        )
        if corner > F(1, 10**14):
            errors.append("backend corner error")
        if normal > F(1, 10**10):
            errors.append("backend normal error")
        tol = F(5, 10**5)
        if not (
            area > 0 and (1 - tol) ** 2 * area2 <= area**2 <= (1 + tol) ** 2 * area2
        ):
            errors.append("backend area error")
        alo, ahi = sqrt_bounds(area2)
        maxima["corner"] = max(maxima["corner"], float(corner))
        maxima["normal"] = max(maxima["normal"], float(normal))
        maxima["area_relative"] = max(
            maxima["area_relative"],
            float(max(abs(area / alo - 1), abs(area / ahi - 1))),
        )


def verify(literal, raw):
    p = json.loads(literal)
    sites = p["sites"]
    dt = word_number(p["dt"])
    ids = [g["id"] for g in sites]
    points = [tuple(map(word_number, g["position"])) for g in sites]
    v = [tuple(map(word_number, g["velocity"])) for g in sites]
    require(
        len(set(ids)) == len(sites) == 69
        and dt > 0
        and all(g["winding"] == [0, 0, 0] for g in sites)
        and all(w == (0, 0, 0) for j, w in enumerate(v) if j != 4)
        and v[4] != (0, 0, 0)
        and list(map(word_number, p["anchor"])) == [0] * 3
        and list(map(word_number, p["width"])) == [1] * 3,
        "literal domain and trajectory",
    )
    lines = Lines(raw)
    nodes = roots_and_knots(lines.row("CLOCK"), points, v, dt)
    stages = []
    maxima = {"corner": 0.0, "area_relative": 0.0, "normal": 0.0}
    for it, k in enumerate(nodes):
        row = lines.row("NODE")
        require(len(row) == 3 and int(row[1]) == k, "stage clock")
        time = F(k, GRID) * dt
        elapsed = word_number(row[2])
        require(elapsed == rounded(time), "rounded elapsed time")
        target = [
            tuple(x + y * time for x, y in zip(pos, vel)) for pos, vel in zip(points, v)
        ]
        cloud = [
            tuple(rounded(x + rounded(y * elapsed)) for x, y in zip(pos, vel))
            for pos, vel in zip(points, v)
        ]
        for id_, expected in zip(ids, cloud):
            entry = lines.row("SITE")
            require(
                len(entry) == 5
                and entry[1] == id_
                and tuple(map(word_number, entry[2:])) == expected,
                "exact E0 cloud words",
            )
        failures = []
        refs = []
        for mode, coords in [("TARGET", target), ("CLOUD", cloud)]:
            triangle = reference(coords, p["periodic"])
            refs.append(triangle)
            require(
                len(triangle) == (3 if 2 <= it <= 4 else 0),
                "independent presence at registered knots",
            )
            for i, j in [(3, 4), (4, 3)]:
                world = exact_face(lines, mode, ids[i], coords[i])
                if len(world) != len(triangle) or set(world) != set(triangle):
                    failures.append(mode + " exact vertices")
                elif world and not positive_orientation(
                    world, minus(coords[j], coords[i])
                ):
                    failures.append(mode + " orientation")
        metrics(lines, refs[1], cloud, ids, failures, maxima)
        stages.append(
            {
                "tag": k,
                "elapsed_word": row[2],
                "positive": bool(refs[0]),
                "failures": failures,
            }
        )
    lines.done()
    return {
        "schema": "m2c-dyadic-face-comparison-v1",
        "passed": all(not s["failures"] for s in stages),
        "literal_sha256": hashlib.sha256(literal).hexdigest(),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
        "periodic": p["periodic"],
        "depth": p["epsilon_exponent"],
        "shift": p["centre_shift_1024"],
        "axes": p["permutation"],
        "stages": stages,
        "maximum_backend_errors": maxima,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ["literal", "native", "review"]:
        parser.add_argument(name, type=Path)
    a = parser.parse_args()
    result = verify(a.literal.read_bytes(), gzip.decompress(a.native.read_bytes()))
    a.review.write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
