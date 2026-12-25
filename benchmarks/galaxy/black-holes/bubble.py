#!/usr/bin/env python3
"""Rebuild the bubble tables from the shock radii in bubble.tsv.

usage: bubble.py radii | verdict

The fit and the distance follow `bubble` in crates/galaxy-sim/tests/holes.rs.
"""

import csv
import math
import sys
from pathlib import Path

ROWS = Path(__file__).resolve().parent / "bubble.tsv"
SIZES = (32, 64)


def exact(time):
    return 0.88 * time**0.6


def tracks():
    with ROWS.open(encoding="utf-8") as lines:
        rows = list(csv.DictReader(lines, delimiter="\t"))
    return {
        n: [(float(row["time"]), float(row[f"radius_{n}"])) for row in rows]
        for n in SIZES
    }


def measure(track):
    """Exponent and largest distance from the exact radius in the fitted interval."""
    used = [(t, r) for t, r in track if 0.18 <= r < 0.45]
    x = [math.log(t) for t, _ in used]
    y = [math.log(r) for _, r in used]
    mx, my = sum(x) / len(x), sum(y) / len(y)
    power = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sum((a - mx) ** 2 for a in x)
    return power, max(abs(r - exact(t)) for t, r in used)


def main():
    track = tracks()
    if sys.argv[1:] == ["radii"]:
        print("| Time | Exact radius | 32³ | 64³ | 32³ too far out | 64³ too far out |")
        print("| ---: | ---: | ---: | ---: | ---: | ---: |")
        for (time, coarse), (_, fine) in list(zip(*track.values()))[2::2]:
            print(
                f"| {time:.3f} | {exact(time):.4f} | {coarse:.4f} | {fine:.4f} "
                f"| {coarse / exact(time) - 1:.1%} | {fine / exact(time) - 1:.1%} |"
            )
    elif sys.argv[1:] == ["verdict"]:
        (low, coarse), (power, fine) = (measure(track[n]) for n in SIZES)
        print("| | 32³ | 64³ | Limit for 64³ | |")
        print("| --- | ---: | ---: | --- | --- |")
        good = "pass" if abs(power - 0.6) <= 0.03 else "**fail**"
        print(f"| Exponent | {low:.3f} | {power:.3f} | 0.6 ± 0.03 | {good} |")
        good = "pass" if fine <= 0.6 * coarse else "**fail**"
        print(
            f"| Largest distance from the exact radius | {coarse:.4f} | {fine:.4f} "
            f"| {0.6 * coarse:.4f} (0.6 times 32³) | {good} |"
        )
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
