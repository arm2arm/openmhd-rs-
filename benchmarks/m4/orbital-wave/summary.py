#!/usr/bin/env python3
"""Tabulate logs named orbit-TURNS-MOTION-N-INTERVALS-LEVEL-END.log.

usage: summary.py DIRECTORY
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"orbit-(\d+)-(through|flow|fixed)-(\d+)-(\d+)-(\d+)-([\d.]+)\.log")
ERRORS = ("radial velocity", "azimuthal velocity", "radial field", "azimuthal field")


def read(path):
    case = {"rows": []}
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.split()
        if not word:
            continue
        if word[0] == "WAVE":
            case["growth2"] = float(word[5])
        elif word[0] == "ROW":
            exact, seen, error = (list(map(float, word[a : a + 4])) for a in (4, 9, 14))
            case["rows"].append((float(word[2]), exact, seen, error))
        elif word[0] == "BUDGET":
            case["drift"] = max(float(word[2]), float(word[4]))
        elif word[0] == "END":
            case["changes"], case["seconds"] = int(word[2]), float(word[10])
            case["gcl"], case["solve"], case["pressure"] = map(float, (word[4], word[6], word[8]))
    return case if "gcl" in case else None


def growth(case):
    """Mean growth rate of the projected wave over the run."""
    first, last = case["rows"][0], case["rows"][-1]
    return math.log(math.hypot(*last[2]) / math.hypot(*first[2])) / (last[0] - first[0])


def slope(sizes, errors):
    """Least-squares order."""
    x = [-math.log(n) for n in sizes]
    y = [math.log(e) for e in errors]
    a, b = sum(x) / len(x), sum(y) / len(y)
    return sum((u - a) * (v - b) for u, v in zip(x, y)) / sum((u - a) ** 2 for u in x)


def main():
    cases = {}
    for path in Path(sys.argv[1]).glob("*.log"):
        if (match := NAME.fullmatch(path.name)) and (case := read(path)):
            cases[(int(match[1]), match[2], int(match[3]), int(match[4]))] = case
    print("| Waves | Cells | N | Intervals | " + " | ".join(n.capitalize() for n in ERRORS), end="")
    print(" | Growth rate | Exact | New faces | Seconds |")
    print("| ---: | --- |" + " ---: |" * (len(ERRORS) + 6))
    for key, c in sorted(cases.items()):
        row = [f"{100 * e:.3f}%" for e in c["rows"][-1][3]]
        rates = ["–", "–"]
        if c["growth2"] > 0:
            rates = [f"{growth(c):.4f}", f"{math.sqrt(c['growth2']):.4f}"]
        cells = [*map(str, key), *row, *rates, str(c["changes"]), f"{c['seconds']:.0f}"]
        print("| " + " | ".join(cells) + " |")
    for turns, motion in sorted({key[:2] for key in cases}):
        found = {key[2]: c for key, c in sorted(cases.items()) if key[:2] == (turns, motion)}
        if len(found) > 1:
            ends = [c["rows"][-1][3] for c in found.values()]
            orders = [slope(found, [e[k] for e in ends]) for k in range(4)]
            print(f"\n{turns} {motion}: orders " + ", ".join(f"{o:.3f}" for o in orders))


if __name__ == "__main__":
    main()
