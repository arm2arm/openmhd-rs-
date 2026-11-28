"""Replay every candidate plane against the original path using integer and rational arithmetic."""

import argparse
import gzip
import hashlib
import json
import struct
from collections import Counter
from fractions import Fraction
from itertools import product
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact(word):
    return Fraction.from_float(struct.unpack(">d", bytes.fromhex(word))[0])


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def at(q, t):
    a, b, c = q
    n, d = t.numerator, t.denominator
    return a * n * n + b * n * d + c * d * d


def polynomial(x, u, width, corner):
    signs = tuple(l if corner & (1 << k) else -l for k, l in enumerate(width))
    return dot(u, u), 2 * dot(x, u) - dot(signs, u), dot(x, x) - dot(signs, x)


def sign_on_closed_piece(q, lo, hi):
    """Does the box slack stay strictly positive on this closed sign piece?"""
    a, b, c = q
    if min(at(q, lo), at(q, hi)) <= 0:
        return False
    return not (a > 0 and lo < Fraction(-b, 2 * a) < hi and 4 * a * c <= b * b)


def positive_slack(x, u, width):
    # An independent construction splits at the coordinate zeros of d(s).
    # On each interval the signs of its coordinates fix |d_a| exactly.
    cuts = {Fraction(0), Fraction(1)}
    for v, w in zip(x, u):
        if w and ((v < 0 < v + w) or (v > 0 > v + w)):
            cuts.add(Fraction(-v, w))
    ordered = sorted(cuts)
    for i, hi in enumerate(ordered[1:]):
        lo = ordered[i]
        mid = (lo + hi) / 2
        corner = sum(
            1 << k
            for k, (v, w) in enumerate(zip(x, u))
            if v * mid.denominator + w * mid.numerator > 0
        )
        if not sign_on_closed_piece(polynomial(x, u, width, corner), lo, hi):
            return False
    return True


def corner_minimum(q):
    a, b, c = q
    if b >= 0:
        return 0, c
    if -b >= 2 * a:
        return 1, a + b + c
    return 2, 4 * a * c - b * b


def witness(code, x, u, width):
    strict = code >= 0x10000
    if strict:
        masks = code - 0x10000
        require(
            0 <= masks <= 65535 and (masks >> 8) & (masks & 255) == 0,
            "invalid corner masks",
        )
        for corner in range(8):
            mode, value = corner_minimum(polynomial(x, u, width, corner))
            recorded = (
                1 if masks & (1 << (8 + corner)) else 2 if masks & (1 << corner) else 0
            )
            require(mode == recorded and value > 0, "strict moving corner certificate")
    else:
        corner, mode = divmod(code - 0x100, 4)
        require(0 <= corner < 8 and mode < 3, "unknown corner witness")
        actual, value = corner_minimum(polynomial(x, u, width, corner))
        require(actual == mode and value <= 0, "retained moving corner certificate")
    return strict


def static_decision(code, x, width):
    slack = sum(v * v - l * abs(v) for v, l in zip(x, width))
    if slack > 0:
        require(code == 0x10000, "static strictly inactive plane")
        return True
    corner, mode = divmod(code - 0x100, 4)
    require(0 <= corner < 8 and mode == 0, "static candidate certificate")
    corner_slack = sum(
        v * v - (1 if corner & (1 << k) else -1) * l * v
        for k, (v, l) in enumerate(zip(x, width))
    )
    require(corner_slack <= 0, "static candidate corner does not witness a cut")
    return False


def intersects(x, u):
    ratios = {Fraction(-a, b) for a, b in zip(x, u) if b}
    if any(a and not b for a, b in zip(x, u)):
        return False
    return not ratios or (len(ratios) == 1 and 0 <= next(iter(ratios)) <= 1)


def parsed(p):
    h = exact(p["dt"])
    width = tuple(map(exact, p["width"]))
    anchor = tuple(map(exact, p["anchor"]))
    require(h > 0 and all(l > 0 for l in width), "path dimensions")
    rows = {}
    values = [*width, *anchor]
    for s in p["sites"]:
        pos = tuple(map(exact, s["position"]))
        vel = tuple(h * exact(w) for w in s["velocity"])
        lift = tuple(x + n * l for x, n, l in zip(pos, s["winding"], width))
        require(s["id"] not in rows, "duplicate site")
        for k, (x, w, a, l) in enumerate(zip(pos, vel, anchor, width)):
            require(a <= x < a + l, "primary representative")
            if not p["periodic"]:
                require(
                    s["winding"][k] == 0 and a < x < a + l and a < x + w < a + l,
                    "strict wall clearances",
                )
        rows[s["id"]] = (lift, vel)
        values.extend((*lift, *vel))
    scale = max(n.denominator for n in values)

    def integral(v):
        out = tuple(n * scale for n in v)
        require(all(n.denominator == 1 for n in out), "common dyadic lattice")
        return tuple(n.numerator for n in out)

    return integral(width), {
        k: (integral(x), integral(u)) for k, (x, u) in rows.items()
    }


def image_limits(q, u, l):
    reach = sum(l)
    lo = tuple(-((reach + max(a, a + b)) // w) for a, b, w in zip(q, u, l))
    hi = tuple((reach - min(a, a + b)) // w for a, b, w in zip(q, u, l))
    return lo, hi


def self_code(n):
    if max(map(abs, n)) > 1:
        return 2
    active = sum(v != 0 for v in n)
    return 1 if active == 1 else 3 + (3 - active)


def verify(p, raw):
    width, sites = parsed(p)
    ids = sorted(sites)
    require(
        len(ids) == 69 and p["schema"] == "s20-binary64-dyadic-path-v1", "S20 source"
    )
    pair = {p["sites"][3]["id"], p["sites"][4]["id"]}
    periodic = p["periodic"]
    lines = iter(raw.decode("ascii").splitlines())
    count = Counter()
    for owner in ids:
        c, v = sites[owner]
        others = ids if periodic else [j for j in ids if j != owner]
        require(
            next(lines).split()
            == ["OWNER", owner, str(len(others)), "0" if periodic else "6"],
            "owner inventory",
        )
        count["owners"] += 1
        for other in others:
            fields = next(lines).split()
            require(
                len(fields) == 9 and fields[:2] == ["ROW", other], "ordered neighbour"
            )
            r, w = sites[other]
            q = tuple(y - x for x, y in zip(c, r))
            u = tuple(y - x for x, y in zip(v, w))
            moving = any(u)
            lo, hi = image_limits(q, u, width) if periodic else ((0, 0, 0), (0, 0, 0))
            require(tuple(map(int, fields[2:8])) == (*lo, *hi), "exact CL3 bounds")
            decisions = fields[-1]
            sizes = tuple(b - a + 1 for a, b in zip(lo, hi))
            length = sizes[0] * sizes[1] * sizes[2] - (owner == other)
            require(len(decisions) == 5 * length, "one proof per raw plane")
            count["rows"] += 1
            count["images"] += length
            pos = 0
            other_is_target = {owner, other} == pair
            for n in product(*(range(a, b + 1) for a, b in zip(lo, hi))):
                if owner == other and n == (0, 0, 0):
                    continue
                code = int(decisions[pos : pos + 5], 16)
                pos += 5
                if owner == other:
                    require(
                        code == self_code(n), "own plane or lower-dimensional contact"
                    )
                    count[
                        {
                            1: "own_axis",
                            2: "own_strict",
                            3: "own_vertex",
                            4: "own_edge",
                        }[code]
                    ] += 1
                    continue
                x = (
                    q[0] + n[0] * width[0],
                    q[1] + n[1] * width[1],
                    q[2] + n[2] * width[2],
                )
                if moving:
                    require(not intersects(x, u), "moving-site collision")
                else:
                    require(any(x), "static-site collision")
                if not periodic:
                    require(code == 0, "bounded competitor")
                    strict = False
                elif moving:
                    strict = positive_slack(x, u, width)
                    require(
                        strict == witness(code, x, u, width),
                        "piecewise minimum and native decision disagree",
                    )
                    count["moving_images"] += 1
                else:
                    strict = static_decision(code, x, width)
                count["real_pruned" if strict else "real_kept"] += 1
                if other_is_target and n == (0, 0, 0):
                    require(not strict, "D–E removed from candidate list")
                    count["challenge_incidents"] += 1
        for k in range(0 if periodic else 6):
            require(next(lines).split() == ["WALL", str(k)], "oriented wall patch")
            count["walls"] += 1
    require(
        next(lines, None) is None and count["challenge_incidents"] == 2,
        "complete path and both target charts",
    )
    return {
        "passed": True,
        "counts": dict(sorted(count.items())),
        "raw_sha256": hashlib.sha256(raw).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("literal", type=Path)
    parser.add_argument("native_gzip", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    original = args.literal.read_bytes()
    result = verify(
        json.loads(original), gzip.decompress(args.native_gzip.read_bytes())
    )
    result["literal_sha256"] = hashlib.sha256(original).hexdigest()
    args.output.write_text(
        json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
