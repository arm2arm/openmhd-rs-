#!/usr/bin/env python3
"""Replay the numerical checks and the comparison with the measured PDF markers."""
import math
from pathlib import Path
from statistics import median

ROOT = Path(__file__).resolve().parent / "rows"
RATIOS = (1, 10, 100)
PAIRS = ((.05, .05), (50., .05), (50., 50.), (.05, 50.), (1., 1.))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def numbers(line, n):
    vals = list(map(float, line.split()))
    require(len(vals) == n and all(map(math.isfinite, vals)), "invalid row")
    return vals


def preflight(mode):
    rows = (ROOT / mode / "preflight.txt").read_text().splitlines()
    require(len(rows) == 17 and rows[-1] == "COMPLETE preflight", "preflight incomplete")
    require(rows[0].startswith("LIMITS ") and
            all(0 <= v < 1e-8 for v in numbers(rows[0][7:], 3)), "analytic checks")
    for line, case in zip(rows[1:-1], [(r, *p) for r in RATIOS for p in PAIRS]):
        require(line.startswith("CHECK "), "missing check")
        xi, qg, qd, rho, norm, _ = numbers(line[6:], 6)
        require((xi, qg, qd) == case and 0 <= rho < 1e-8 and 0 <= norm < 1e-5,
                f"independent integration for {case}")


def load(mode, xi):
    lines = (ROOT / mode / f"{xi}.txt").read_text().splitlines()
    header = "PROFILE x " + " ".join(f"numeric{j} model{j}" for j in range(5))
    require(len(lines) == 405 and lines[0] == header and
            lines[302] == "MAP rows=Qd columns=Qg log10_error" and
            lines[-1] == f"COMPLETE {xi}", "incomplete map")
    profiles = [numbers(s, 11) for s in lines[1:302]]
    for i, row in enumerate(profiles):
        require(math.isclose(row[0], 10**(i/100 - 2), rel_tol=1e-11) and
                all(0 <= r <= 1 for r in row[1:]), "profile range")
        if i:
            require(all(r <= p for r, p in zip(row[1:], profiles[i-1][1:])), "non-monotone")
    grid = [numbers(s, 101) for s in lines[303:-1]]
    if xi == 1:
        require(max(abs(grid[j][i] - grid[i][j]) for i in range(101)
                    for j in range(i)) < 1e-8, "Q exchange symmetry")
    return profiles, grid


def halfway(profile, k):
    col = 1 + 2*k
    for a, b in zip(profile, profile[1:]):
        if b[col] <= .5 < a[col]:
            return a[0] + (.5 - a[col]) * (b[0] - a[0]) / (b[col] - a[col])
    raise ValueError("half-density point missing")


def compare(mode):
    preflight(mode)
    data = {xi: load(mode, xi) for xi in RATIOS}
    heights, colours, used = [], [], set()
    for line in (ROOT / "markers.txt").read_text().splitlines():
        kind, ratio, *indices, value = line.split()
        key = (kind, ratio, *indices)
        require(key not in used, "duplicate marker")
        used.add(key)
        prof, grid = data[int(ratio)]
        v = float(value)
        if kind == "HEIGHT":
            k, = map(int, indices)
            require(0 <= k < len(PAIRS) and .01 < v < 10, "height marker")
            heights.append(abs(halfway(prof, k) / v - 1))
        else:
            i, j = map(int, indices)
            require(kind == "COLOUR" and i in range(10, 100, 20)
                    and j in range(10, 100, 20) and -8.73 < v < -3.04, "colour sample")
            colours.append(abs(grid[j][i] - v))
    require((len(heights), len(colours)) == (13, 69), "incomplete reference samples")
    print(f"{mode} | {halfway(data[1][0], 0):.5f} | {median(heights):.2%} | "
          f"{max(heights):.2%} | {median(colours):.3f} | {max(colours):.3f}")


if __name__ == "__main__":
    for method in ("printed", "comparison"):
        compare(method)
