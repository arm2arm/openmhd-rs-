#!/usr/bin/env python3
"""Replay the limits in PROTOCOL.md against solver output and checkpoint hashes."""

import math
import re
import sys
from pathlib import Path
from typing import NamedTuple

PLANAR = (16, 32, 64)
SIZES = dict.fromkeys(("winding", "epicycle", "entropy", "alfven"), PLANAR)
SIZES["three"] = (8, 16, 32)
EPS = 1e-5


class End(NamedTuple):
    one: float
    two: float
    density: float
    pressure: float
    mass: float
    px: float
    py: float
    pz: float
    energy: float
    mean: float
    centred: float
    face: float
    work: float


def parse(cases):
    expected = {(name, n) for name, sizes in SIZES.items() for n in sizes}
    rows = {}
    for line in cases.splitlines():
        words = line.split()
        if len(words) != 18 or words[0] != "END" or not re.fullmatch("[0-9a-f]{64}", words[-1]):
            raise ValueError("invalid END record")
        key = words[1], int(words[2])
        if key not in expected or key in rows or int(words[3]) != 12 * key[1]:
            raise ValueError(f"unknown, duplicate or incomplete case {key}")
        row = End(*map(float, words[4:-1]))
        if not all(map(math.isfinite, row)) or min(row.one, row.two, row.mean, row.centred, row.face) < 0:
            raise ValueError(f"nonfinite measurement or negative error in {key}")
        rows[key] = row
    if expected != rows.keys():
        raise ValueError(f"missing cases {sorted(expected - rows.keys())}")
    return rows


def identical(files):
    hashes = {}
    for line in files.splitlines():
        digest, name = line.split()
        if name in hashes or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("invalid checkpoint record")
        hashes[name] = digest
    if set(hashes) != {"single.bin", "double.bin", "resumed.bin"}:
        raise ValueError("incomplete layout comparison")
    return len(set(hashes.values())) == 1


def crossing_rows(text):
    rows = {}
    for line in text.splitlines():
        words = line.split()
        if len(words) != 7 or words[0] != "CROSS":
            raise ValueError("invalid crossing record")
        n = int(words[1])
        values = list(map(float, words[2:]))
        if n in rows or not all(math.isfinite(x) and x >= 0 for x in values):
            raise ValueError("duplicate or invalid crossing record")
        rows[n] = values
    if rows.keys() != set(PLANAR):
        raise ValueError("incomplete crossing comparison")
    return [rows[n] for n in PLANAR]


def evaluate(cases, files, crossing):
    rows = parse(cases)
    cross = crossing_rows(crossing)
    checks = []

    def check(label, actual, limit, passed):
        checks.append((label, actual, limit, "pass" if passed else "FAIL"))

    def bound(label, value, limit):
        check(label, f"{value:.5g}", f"≤ {limit:g}", value <= limit)

    def series(name, field):
        return [getattr(rows[name, n], field) for n in SIZES[name]]

    for col in ("density", "pressure"):
        value = min(getattr(row, col) for row in rows.values())
        check(f"Minimum endpoint {col}", f"{value:.5g}", "> 0", value > 0)
    for col in ("mass", "px", "py", "pz", "energy"):
        bound(f"Maximum absolute {col} residual",
              max(abs(getattr(row, col)) for row in rows.values()), 1e-10)
    bound("Mean field error", max(row.mean for row in rows.values()), 1e-11)
    bound("Maximum endpoint centred divergence / N", max(row.centred for row in rows.values()), 1e-11)
    bound("Steady shear and uniform field", max(series("winding", "one")), 1e-11)
    target = ((0.25 - 1.5 * 0.125) ** 2 - 0.25 ** 2) / 2
    work = max(abs(value - target) for value in series("winding", "work"))
    bound("Seam work error", max(work, *series("winding", "two")), 1e-11)
    epicycle = rows["epicycle", PLANAR[-1]]
    bound("Finest epicycle velocity error", max(epicycle.one, epicycle.two), 1e-6)

    waves = []

    def wave(label, values, limit):
        a, b, c = values
        order = (math.log2(a) - math.log2(c)) / 2 if min(a, c) > 0 else None
        passed = a > b > c and c <= limit and order is not None and order >= 1.7
        waves.append((label, f"{a:.5g}", f"{b:.5g}", f"{c:.5g}",
                      f"{order:.3f}" if order is not None else "undefined",
                      "pass" if passed else "FAIL"))

    for name, field, label in [
        ("entropy", "one", "Entropy density"),
        ("alfven", "one", "Alfvén Bz"),
        ("alfven", "two", "Alfvén vz"),
        ("three", "one", "3D Bx"),
        ("three", "two", "3D By"),
    ]:
        wave(label, series(name, field), 0.05 if name == "three" else 0.02)

    wave("Radial crossing Bz", [row[0] for row in cross], 0.02)
    bound("Crossing budget residual", max(row[1] for row in cross), 1e-10)
    bound("Crossing mean field error", max(row[2] for row in cross), 1e-11)
    bound("Crossing centred divergence / N", max(row[3] for row in cross), 1e-11)

    a, b, c = [value / EPS for value in series("three", "face")]
    check("3D face divergence / (N ε)", f"{a:.5g}, {b:.5g}, {c:.5g}",
          "decreasing, last < 0.05", a > b > c and c < 0.05)
    same = identical(files)
    check("Layouts and restart", "identical" if same else "different", "same bytes", same)
    return waves, checks


def report(folder):
    waves, checks = evaluate((folder / "cases.txt").read_text(),
                             (folder / "checkpoints.sha256").read_text(),
                             (folder / "crossing.txt").read_text())
    print("| Wave | Coarse | Middle | Fine | Order | Verdict |")
    print("| --- | ---: | ---: | ---: | ---: | --- |")
    for row in waves:
        print("| " + " | ".join(row) + " |")
    print()
    print("| Check | Measured | Required | Verdict |")
    print("| --- | ---: | --- | --- |")
    for row in checks:
        print("| " + " | ".join(row) + " |")
    return all(row[-1] == "pass" for row in waves + checks)


if __name__ == "__main__":
    try:
        sys.exit(0 if report(Path(sys.argv[1])) else 1)
    except (IndexError, OSError, ValueError) as error:
        sys.exit(f"Invalid magnetic shear evidence: {error}")
