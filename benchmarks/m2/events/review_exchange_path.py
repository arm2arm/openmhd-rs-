"""Check a candidate DE face exchange against the original area and mass enclosures."""

import argparse
import gzip
import hashlib
import heapq
import json
import math
from fractions import Fraction as F
from pathlib import Path

from review_contact_path import (
    AXES,
    CLOCK_MODES,
    cross,
    dot,
    extra_ticks,
    minus,
    plus,
    reference,
    require,
    rounded,
    solve,
    sqrt_bounds,
    word_number,
)

NAMES = (
    "area",
    "mass",
    "momentum_x",
    "momentum_y",
    "momentum_z",
    "energy",
    "induction_x",
    "induction_y",
    "induction_z",
)
FIELD_ORDER = (
    "gamma",
    "p",
    "rho0",
    "rho_x",
    "rho_y",
    "rho_z",
    "potential_amplitude",
    "vx",
    "vy",
    "vz",
    "bx",
    "by",
    "bz",
)
GRID = 1 << 20
MACRO_MODE = "macro-resolved"
ZERO = (F(0),) * len(NAMES)


def sha(body):
    return hashlib.sha256(body).hexdigest()


def original_bodies(folder):
    bodies = {
        k: (folder / (k + ".json")).read_bytes()
        for k in ("literal", "certificate", "area", "mass")
    }
    p, c, a, m = (json.loads(b) for b in bodies.values())
    hashes = {k: sha(b) for k, b in bodies.items()}
    require(
        [v["schema"] for v in (p, c, a, m)]
        == [
            "s20-binary64-dyadic-path-v1",
            "s20-de-face-presence-v1",
            "s20-de-time-integrated-area-v1",
            "s20-de-analytic-mass-exchange-v1",
        ],
        "original schemas",
    )
    require(
        p["periodic"] is True
        and all(
            z["image"] == [0, 0, 0]
            and z["pair"] == [g["id"] for g in p["sites"][3:5]]
            and z["payload_sha256"] == hashes["literal"]
            for z in (c, a, m)
        )
        and a["presence_certificate_sha256"] == hashes["certificate"]
        and m["original_area_sha256"] == hashes["area"]
        and F(a["physical_dt"]) == F(m["physical_dt"]) == word_number(p["dt"])
        and m["orientation"] == "outward from D to E",
        "original literal, orientation, physical time and reference links",
    )
    return p, c, a, m, hashes


class Trajectory:
    def __init__(self, p, c):
        self.dt = word_number(p["dt"])
        self.ids = [v["id"] for v in p["sites"]]
        self.start = [tuple(map(word_number, v["position"])) for v in p["sites"]]
        velocities = [tuple(map(word_number, v["velocity"])) for v in p["sites"]]
        self.w = velocities[4]
        require(
            self.dt > 0
            and self.dt / GRID >= F(1, 1 << 45)
            and word_number(p["t0"]) == 0
            and len(self.start) == len(set(self.ids)) == 69
            and self.ids == sorted(self.ids)
            and all(v["winding"] == [0, 0, 0] for v in p["sites"])
            and all(w == (0, 0, 0) for i, w in enumerate(velocities) if i != 4)
            and sum(w != 0 for w in self.w) == 1
            and list(map(word_number, p["anchor"])) == [0] * 3
            and list(map(word_number, p["width"])) == [1] * 3,
            "original clock, single moving axis and owner chart",
        )
        d, e = self.start[3:5]
        rows = [minus(x, d) for x in self.start[:3]]
        self.center = plus(d, solve(rows, [dot(g, g) / 2 for g in rows]))
        self.radius2 = dot(minus(d, self.center), minus(d, self.center))
        delta = tuple(self.dt * w for w in self.w)
        u = minus(e, self.center)
        self.A, self.B, self.C = map(F, c["predicate_coefficients"])
        require(
            (self.A, self.B, self.C)
            == (dot(delta, delta), 2 * dot(delta, u), dot(u, u) - self.radius2)
            and self.A > 0,
            "independent exact sphere predicate",
        )
        # RN is monotone. On this one-axis trajectory every rounded point lies
        # on the segment between the rounded endpoints. Each cone weight is affine.
        for t in (F(0), self.dt):
            end = self.rounded_site(t)
            require(
                all(0 < x < 1 for x in end)
                and min(solve(list(zip(*rows)), minus(end, d))) > 0,
                "strict three-side cone throughout the rounded path",
            )
        self.roots = [tuple(map(F, b)) for b in c["root_s_bounds"]]

    def rounded_site(self, elapsed):
        return tuple(
            rounded(x + rounded(w * elapsed)) for x, w in zip(self.start[4], self.w)
        )

    def clock(self, header, level, branch, spans=()):
        tokens = header.split()
        require(len(tokens) == 10 and tokens[0] == "CLOCK", "native clock record")
        bits, declared_level, witness, include, root_bits, *root_words = map(int, tokens[1:])
        grid = spans[-1][1] if spans else GRID
        require(
            bits == grid.bit_length() - 1
            and declared_level == level
            and 8 <= level <= bits
            and (
                (spans and branch == MACRO_MODE and include == 3)
                or (not spans and branch in CLOCK_MODES and include == CLOCK_MODES.index(branch))
            )
            and root_bits == 48,
            "clock levels and branch",
        )
        for bounds, low, high in zip(self.roots, root_words[::2], root_words[1::2]):
            require(
                0 < low <= high < (1 << 48)
                and high - low <= 1
                and F(low, 1 << 48) <= bounds[0] <= bounds[1] <= F(high, 1 << 48),
                "both Rust root bounds enclose the original 384-bit intervals",
            )
        midpoint = -self.B / (2 * self.A)
        x = midpoint * grid
        choices = set()
        for lo, hi, local_bits in spans or [(0, GRID, 20)]:
            stride = (hi - lo) >> local_bits
            left = math.floor(x / stride) * stride
            choices.update(max(lo, min(hi, k)) for k in (left, left + stride))
        nearest = min(choices, key=lambda k: (abs(k - x), k))
        require(
            witness == nearest and self.roots[0][1] < F(witness, grid) < self.roots[1][0],
            "first eligible midpoint tick with earlier tie breaking",
        )
        return witness


def macro_spans(lines, duration, level, count):
    """Derive each CL6 quantum from the prescribed physical duration and start."""
    require(type(count) is int and count in (1, 2, 4) and level == 10, "registered macro partition")
    h = duration / count
    require(h > 0 and h == rounded(h), "exact representable macro duration")
    bits = []
    for j in range(count):
        floor = max(h / (1 << 20), max(abs(rounded(j * h)), h, F(1)) / (1 << 45))
        usable = [n for n in range(level, 21) if h / (1 << n) >= floor]
        require(usable, "resolvable local clock")
        bits.append(max(usable))
    width = 1 << max(bits)
    expected = ["PARTITION", str(count), str(level), str((count * width).bit_length() - 1)]
    require(next(lines, "").split() == expected, "declared macro partition and path resolution")
    spans = []
    for j, local_bits in enumerate(bits):
        lo, hi = j * width, (j + 1) * width
        fields = next(lines, "").split()
        require(
            len(fields) == 8
            and fields[:5] == ["MACRO", str(j), str(lo), str(hi), str(local_bits)]
            and tuple(map(word_number, fields[5:])) == (rounded(j * h), rounded((j + 1) * h), h),
            "actual local clock, physical duration and both macro endpoints",
        )
        spans.append((lo, hi, local_bits))
    return spans


def macro_knots(spans, level, roots):
    grid = spans[-1][1]
    # The candidate exports 48-bit isolators. Round the independent, tighter bounds
    # out to that precision before placing the two physical guard nodes.
    den = 1 << 48
    birth = F(math.floor(den * roots[0][0]), den)
    death = F(math.ceil(den * roots[1][1]), den)
    knots = set()
    for lo, hi, bits in spans:
        knots.update(range(lo, hi + 1, (hi - lo) >> level))
        quantum = (hi - lo) >> bits
        first = max(lo, math.floor(grid * birth / quantum) * quantum)
        last = min(hi, math.ceil(grid * death / quantum) * quantum)
        knots.update(range(first, last + 1, quantum))
    return sorted(knots)


def physical_rates(parameters, x, t, n, wn):
    def scalar(name):
        return float(word_number(parameters[name]))

    flow = [scalar("v" + j) for j in "xyz"]
    q = [math.tau * (xi - vi * t) for xi, vi in zip(x, flow)]
    sn = [math.sin(s) for s in q]
    cs = [math.cos(s) for s in q]
    rho = scalar("rho0") + math.fsum(
        scalar("rho_" + j) * f for j, f in zip("xyz", (sn[0], cs[1], sn[2]))
    )
    b = [
        scalar("b" + j)
        + math.tau
        * scalar("potential_amplitude")
        * sn[i]
        * (cs[(i + 1) % 3] - cs[(i - 1) % 3])
        for i, j in enumerate("xyz")
    ]

    def fdot(v, w):
        return math.fsum(a * b for a, b in zip(v, w))

    vn, bn = fdot(n, flow), fdot(n, b)
    pressure, gamma = scalar("p"), scalar("gamma")
    magnetic = fdot(b, b) / 2
    total = pressure / (gamma - 1) + rho * fdot(flow, flow) / 2 + magnetic
    factor = vn - wn
    return [
        rho * factor,
        *[
            rho * vi * factor + (pressure + magnetic) * ni - bn * bi
            for vi, ni, bi in zip(flow, n, b)
        ],
        total * factor + (pressure + magnetic) * vn - bn * fdot(flow, b),
        *[bi * factor for bi in b],
    ]


def check_face(fields, tick, stage, rates, path, parameters, coords, vertices):
    require(
        len(fields) == 12
        and int(fields[1]) == tick
        and int(fields[2]) >= 0
        and fields[3:5] == path.ids[3:5],
        "canonical positive backend face",
    )
    values = list(map(word_number, fields[5:]))
    x, n, wn = values[:3], values[3:6], values[6]
    centroid = [sum(v[i] for v in vertices) / 3 for i in AXES]
    edge = minus(coords[4], coords[3])
    length = sqrt_bounds(dot(edge, edge))
    area_vector = cross(
        minus(vertices[1], vertices[0]), minus(vertices[2], vertices[0])
    )
    area2 = dot(area_vector, area_vector) / 4
    area = rates[0]
    delta = F(5, 100000)
    require(
        area > 0 and (1 - delta) ** 2 * area2 <= area**2 <= (1 + delta) ** 2 * area2,
        "positive rounded-cloud area error",
    )
    normal_error = max(abs(ni - d / bound) for ni, d in zip(n, edge) for bound in length)
    speed_numerator = dot(minus(coords[4], centroid), path.w)
    speed_error = max(abs(wn - speed_numerator / bound) for bound in length)
    require(
        max(abs(a - b) for a, b in zip(x, centroid)) <= F(1, 10**14)
        and normal_error <= F(1, 10**10)
        and speed_error <= F(1, 10**10) * max(F(1), sum(abs(v) for v in path.w)),
        "centroid, oriented normal and analytic bisector speed",
    )
    expected = physical_rates(
        parameters, list(map(float, x)), float(stage), list(map(float, n)), float(wn)
    )
    scale = max(1.0, *map(abs, expected))
    require(
        all(
            abs(float(value / area) - theory) <= 128 * math.ulp(1.0) * scale
            for value, theory in zip(rates[1:], expected)
        ),
        "all eight prescribed flux densities at reported centroid and clock",
    )


def linear_integrals(h, a, b):
    signed = h * (a + b) / 2
    if a * b >= 0:
        return signed, abs(signed)
    t = a / (a - b)
    return signed, h * (t * abs(a) + (1 - t) * abs(b)) / 2


def interval_error(value, bounds, scale=None):
    lo, hi = map(F, bounds)
    denom = lo if scale is None else scale
    require(
        lo <= hi and denom > 0, "ordered control interval and positive normalization"
    )
    error = max(abs(value - lo), abs(value - hi)) / denom
    return {
        "value": float(value),
        "lower": float(lo),
        "upper": float(hi),
        "normalized_error_upper": float(error),
    }, error


def verify(folder, raw, level, branch, macro_count=None):
    p, c, a, m, hashes = original_bodies(folder)
    path = Trajectory(p, c)
    lines = iter(raw.decode("ascii").splitlines())
    require((macro_count is not None) == (branch == MACRO_MODE), "distinct macro clock mode")
    spans = macro_spans(lines, path.dt, level, macro_count) if macro_count is not None else []
    grid = spans[-1][1] if spans else GRID
    witness = path.clock(next(lines), level, branch, spans)
    totals = list(ZERO)
    absolute = list(ZERO)
    previous = None
    hits = 0
    occupied_intervals = 0
    stages = 0
    positive_ticks = []
    if spans:
        knots = macro_knots(spans, level, path.roots)
        require(witness in knots, "compulsory local witness")
    else:
        extra = extra_ticks(
            20, level, witness, path.roots[0][0], path.roots[1][1], CLOCK_MODES.index(branch)
        )
        knots = heapq.merge(range(0, grid + 1, grid >> level), extra)
    for tick in knots:
        s = F(tick, grid)
        exact_t = s * path.dt
        t = rounded(exact_t)
        moving = path.rounded_site(t)
        v = minus(moving, path.center)
        rounded_gap = dot(v, v) - path.radius2
        target = (path.A * s + path.B) * s + path.C < 0
        positive = rounded_gap < 0
        require(positive == target, "exact target and rounded E0 cloud agree")
        face = next(lines).split() if positive else None
        fields = next(lines).split()
        require(
            len(fields) == 15
            and fields[:2] == ["STAGE", str(tick)]
            and word_number(fields[2]) == word_number(fields[3]) == t
            and fields[4:6] == [str(int(not positive)), str(int(positive))],
            "actual stage, time and exact exclusions",
        )
        rates = tuple(map(word_number, fields[6:]))
        if positive:
            require(face[0] == "FACE", "backend face supplied an actual physical rate")
            cloud = list(path.start)
            cloud[4] = moving
            vertices = reference(cloud, True)
            require(len(vertices) == 3, "positive all-site clipped triangle")
            check_face(face, tick, t, rates, path, p["field_parameters"], cloud, vertices)
            hits += 1
            if spans:
                positive_ticks.append(tick)
        else:
            require(rates == ZERO, "absent face has zero rate in all channels")
        if previous:
            old, old_rates = previous
            h = rounded(F(tick - old, grid) * path.dt)
            step = next(lines).split()
            require(
                len(step) == 5
                and step[:3] == ["STEP", str(old), str(tick)]
                and word_number(step[3]) == h > 0
                and word_number(step[4]) == rounded(h / 2) > 0,
                "actual positive endpoint weights",
            )
            if any(old_rates) or any(rates):
                occupied_intervals += 1
                for k, (left, right) in enumerate(zip(old_rates, rates)):
                    signed, exposure = linear_integrals(h, left, right)
                    totals[k] += signed
                    absolute[k] += exposure
        previous = tick, rates
        stages += 1
    row = next(lines).split()
    require(
        len(row) == 20 and row[:2] == ["EXCHANGE", str(hits)] and next(lines, None) is None,
        "complete accepted-branch report",
    )
    reported = list(map(word_number, row[2:]))
    for i, (expected, actual) in enumerate(zip(totals + absolute, reported)):
        scale = absolute[i % len(NAMES)]
        require(
            abs(expected - actual) <= F(16 * (occupied_intervals + 1), 1 << 52) * scale,
            "signed and zero-crossing time-absolute integral of raw rates",
        )
    area, error_a = interval_error(reported[0], a["area_time"])
    mass = m["physical_mass_exchange"]
    abs_mass, error_m = interval_error(reported[len(NAMES) + 1], mass["Jcent"])
    signed = {
        k: interval_error(reported[1], mass[k], F(mass["Jcent"][0]))[0]
        for k in ("I_cent", "I_surface")
    }
    return {
        "schema": "m2c-prescribed-macro-exchange-comparison-v1"
        if spans
        else "m2c-transient-analytic-exchange-comparison-v1",
        **(
            {
                "macro_partition": {
                    "count": macro_count,
                    "grid": grid,
                    "spans": list(map(list, spans)),
                    "positive_ticks": positive_ticks,
                }
            }
            if spans
            else {}
        ),
        "verified": True,
        "passed": hits > 0 and max(error_a, error_m) <= F(1, 100),
        "branch": branch,
        "level": level,
        "knots": stages,
        "witness_tick": witness,
        "positive_stages": hits,
        "positive_intervals": occupied_intervals,
        "originals": hashes,
        "raw_sha256": sha(raw),
        "Jarea": area,
        "Jcent": abs_mass,
        "signed_mass": signed,
        "signed": {k: float(value) for k, value in zip(NAMES, reported[: len(NAMES)])},
        "time_absolute": {k: float(value) for k, value in zip(NAMES, reported[len(NAMES) :])},
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("originals", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("level", type=int)
    parser.add_argument("branch", choices=(*CLOCK_MODES, MACRO_MODE))
    parser.add_argument("output", type=Path)
    parser.add_argument("--macro-parts", type=int, choices=(1, 2, 4))
    args = parser.parse_args()
    report = verify(
        args.originals,
        gzip.decompress(args.native.read_bytes()),
        args.level,
        args.branch,
        args.macro_parts,
    )
    args.output.write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n")
