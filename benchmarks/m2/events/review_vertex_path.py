"""Compare the original moving halfspace polynomials with exact rational determinants."""

import argparse
import gzip
import hashlib
import json
from fractions import Fraction as F
from itertools import product
from math import comb
from pathlib import Path

from review_contact_path import Lines, component, require
from review_plane_path import image_limits, parsed, positive_slack

ZERO = (0, 0, 0)
TIMES = tuple(F(j, 5) for j in range(6))
UNIT = 1 << 48


def competitor_keys(periodic, width, sites, owner):
    pos, velocity = sites[owner]
    keys = {("W", i) for i in range(6)} if not periodic else set()
    for other, (peer, speed) in sites.items():
        q = tuple(a - b for a, b in zip(peer, pos))
        drift = tuple(a - b for a, b in zip(speed, velocity))
        if not periodic:
            if other != owner:
                keys.add(("P", other, *ZERO))
            continue
        lo, hi = image_limits(q, drift, width)
        for n in product(*(range(a, b + 1) for a, b in zip(lo, hi))):
            if owner == other:
                keep = n != ZERO and max(map(abs, n)) == 1
            else:
                x = tuple(a + d * l for a, d, l in zip(q, n, width))
                if drift == ZERO:
                    keep = sum(b * b - l * abs(b) for b, l in zip(x, width)) <= 0
                else:
                    keep = not positive_slack(x, drift, width)
            if keep:
                keys.add(("P", other, *n))
    return sorted(keys)


def plane_at(key, j, sites, width, owner):
    # At s=j/5 take one integer lattice for coordinates. All augmented
    # plane entries below are scaled by the common square of that lattice.
    size = 5 * width[0]
    base, v = sites[owner]
    if key[0] == "W":
        axis, high = divmod(key[1], 2)
        pt = 5 * base[axis] + j * v[axis]
        a = [0] * 3
        a[axis] = size * size * (1 if high else -1)
        return (*a, size * (size - pt if high else pt))
    _, peer, *image = key
    pos, speed = sites[peer]
    d = tuple(
        5 * (x + n * l - y) + j * (u - w)
        for x, n, l, y, u, w in zip(pos, image, width, base, speed, v)
    )
    return (*(2 * x * size for x in d), sum(x * x for x in d))


def det(m, cols):
    x, y, z = ([r[k] for k in cols] for r in m)
    return sum(
        x[k] * (y[(k + 1) % 3] * z[(k + 2) % 3] - y[(k + 2) % 3] * z[(k + 1) % 3])
        for k in range(3)
    )


def unique_coefficients(words, degree):
    c = tuple(map(component, words))
    require(
        len(c) <= degree + 1 and (not c or c[-1] != 0),
        "degree and canonical leading term",
    )
    return c


def evaluate(c, t):
    value = F(0)
    for a in reversed(c):
        value = value * t + a
    return value


def compare(c, samples, scale):
    require(
        all(evaluate(c, t) * scale == expected for t, expected in zip(TIMES, samples)),
        "exact determinant at six distinct times",
    )


def bernstein_positive(c, lo, hi):
    # On the unit parameter t write s=lo+(hi-lo)t. Convert power terms
    # into the nonnegative Bernstein basis, then split exactly if needed.
    require(c, "zero strict clearance")
    n = len(c) - 1
    b = [
        sum(c[d] * comb(d, k) * lo ** (d - k) * (hi - lo) ** k for d in range(k, n + 1))
        for k in range(n + 1)
    ]
    weights = [
        sum(b[k] * F(comb(j, k), comb(n, k)) for k in range(j + 1))
        for j in range(n + 1)
    ]
    todo = [(weights, 0)]
    while todo:
        row, depth = todo.pop()
        if min(row) > 0:
            continue
        require(
            row[0] > 0 and row[-1] > 0 and depth < 48,
            "strict Bernstein interval clearance",
        )
        left, right = [row[0]], [row[-1]]
        while len(row) > 1:
            row = [(row[j - 1] + row[j]) / 2 for j in range(1, len(row))]
            left.append(row[0])
            right.append(row[-1])
        todo.extend([(left, depth + 1), (right[::-1], depth + 1)])


def check(literal, reference, raw):
    p, original = json.loads(literal), json.loads(reference)
    digest = lambda data: hashlib.sha256(data).hexdigest()
    width, sites = parsed(p)
    require(
        p["width"] == ["3ff0000000000000"] * 3
        and p["anchor"] == ["0" * 16] * 3
        and len(sites) == 69,
        "unit-box originals",
    )
    ids = [site["id"] for site in p["sites"]]
    require(
        original["payload_sha256"] == digest(literal)
        and original["pair"] == ids[3:5]
        and original["absent_outside"]
        and original["area_at_roots"] == "0"
        and F(original["minimum_cone_coefficient"]) > 0
        and F(original["minimum_squared_distance_margin"]) > 0,
        "independent full-interval geometric certificate",
    )
    refroots = [tuple(map(F, r)) for r in original["root_s_bounds"]]
    reference_poly = list(reversed(list(map(F, original["predicate_coefficients"]))))
    lines = Lines(raw)
    evidence = []
    scale = 5 * width[0]
    for owner, peer in [(ids[3], ids[4]), (ids[4], ids[3])]:
        keys = competitor_keys(p["periodic"], width, sites, owner)
        header = lines.row("OWNER")
        require(
            len(header) == 5 and header[1] == owner and int(header[2]) == len(keys),
            "complete owner plane inventory",
        )
        sign, guards = map(int, header[3:])
        require(
            sign in (-1, 1) and guards == 3 * (len(keys) - 4),
            "three vertex clearance inventories",
        )
        tags = lines.row("ROOTS")
        require(len(tags) == 8 and tags[1] == "48", "48-bit root clock")
        a, b, m, c, d, n = map(int, tags[2:])
        require(
            0 < a <= b < c <= d < UNIT and m == n == 1 and b - a <= 1 and d - c <= 1,
            "two isolated simple roots",
        )
        for (l, h), (u, v) in zip([(a, b), (c, d)], refroots):
            require(
                F(l, UNIT) <= u <= v <= F(h, UNIT)
                and (h - l) * 10**10 <= UNIT
                and (h - l) * 10**8 <= c - b,
                "absolute and exposure-relative reference enclosure",
            )
        core = unique_coefficients(lines.row("CORE")[1:], 5)
        require(
            len(core) == len(reference_poly) == 3
            and all(
                x * reference_poly[-1] == y * core[-1]
                for x, y in zip(core, reference_poly)
            )
            and core[0] * sign < 0
            and sum(core) * sign < 0
            and evaluate(core, F(b + c, 2 * UNIT)) * sign > 0,
            "independent quadratic contact and side signs",
        )
        samples = [
            {k: plane_at(k, j, sites, width, owner) for k in keys} for j in range(6)
        ]
        sides = [("P", id_, *ZERO) for id_ in ids[:3]]
        face = ("P", peer, *ZERO)
        for i, omit in enumerate(sides):
            require(lines.row("VERTEX") == ["VERTEX", str(i)], "cyclic vertex ordering")
            basis = [face, sides[(i + 1) % 3], sides[(i + 2) % 3]]
            cramer = []
            for cols, tag in [
                ((0, 1, 2), "DELTA"),
                ((3, 1, 2), "NX"),
                ((0, 3, 2), "NY"),
                ((0, 1, 3), "NZ"),
            ]:
                coeff = unique_coefficients(
                    lines.row(tag)[1:], 3 if tag == "DELTA" else 4
                )
                points = [det([rows[k] for k in basis], cols) for rows in samples]
                compare(coeff, points, scale**6)
                if tag == "DELTA":
                    bernstein_positive([sign * x for x in coeff], F(0), F(1))
                cramer.append(points)
            for key in keys:
                line = lines.row(key[0])
                require(
                    line[: len(key)] == list(map(str, key)),
                    "complete ordered constraint",
                )
                coeff = unique_coefficients(line[len(key) :], 5)
                direct = []
                for j, rows in enumerate(samples):
                    x, y, z, offset = rows[key]
                    rank, nx, ny, nz = (v[j] for v in cramer)
                    direct.append(offset * rank - x * nx - y * ny - z * nz)
                compare(coeff, direct, scale**8)
                if key in basis:
                    require(not coeff, "three active equalities")
                elif key == omit:
                    require(coeff == core, "cyclic four-plane determinant equality")
                else:
                    bernstein_positive(
                        [sign * x for x in coeff], F(a, UNIT), F(d, UNIT)
                    )
        evidence.append(
            {
                "owner": owner,
                "planes": len(keys),
                "guards": guards,
                "sign": sign,
                "brackets": [a, b, c, d],
                "polynomial_checks": 1 + 3 * (4 + len(keys)),
            }
        )
    require(
        evidence[0]["brackets"] == evidence[1]["brackets"]
        and evidence[0]["sign"] == -evidence[1]["sign"],
        "shared opposite-owner presence interval",
    )
    for i in range(2):
        require(
            lines.row("MATCH") == ["MATCH", str(i), "0", "0"],
            "two algebraic chart signs",
        )
    lines.done()
    return {
        "schema": "m2c-triangular-support-comparison-v1",
        "passed": True,
        "owners": evidence,
        "axes": p["permutation"],
        "depth": p["epsilon_exponent"],
        "shift": p["centre_shift_1024"],
        "periodic": p["periodic"],
        "literal_sha256": digest(literal),
        "certificate_sha256": digest(reference),
        "raw_sha256": digest(raw),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("literal", "certificate", "native", "review"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    report = check(
        args.literal.read_bytes(),
        args.certificate.read_bytes(),
        gzip.decompress(args.native.read_bytes()),
    )
    args.review.write_text(
        json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
    )
