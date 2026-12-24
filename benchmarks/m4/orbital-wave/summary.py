#!/usr/bin/env python3
"""Apply PROTOCOL.md to logs named orbit-TURNS-MOTION-N-INTERVALS-LEVEL-END.log.

usage: summary.py DIRECTORY
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"orbit-(\d+)-(through|flow|fixed)-(\d+)-(\d+)-(\d+)-([\d.]+)\.log")
SIZES = (8, 16, 32)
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


def judge(cases, turns, motion):
    found = [cases.get((turns, motion, n, 12 * n)) for n in SIZES]
    if not all(found):
        print(f"\nNO VERDICT {turns} {motion}")
        return False
    print(f"\n{turns} {motion}")
    grows, last = turns == 1, found[-1]
    checks = {}
    for k, name in enumerate(ERRORS):
        errors = [c["rows"][-1][3][k] for c in found]
        order = slope(SIZES, errors)
        print(f"  {name}: order {order:.3f}, finest {errors[-1]:.3%}")
        checks[f"{name} order"] = order >= 1.8
        checks[f"{name} size"] = errors[-1] <= (0.005 if grows else 0.03)
    if grows:
        ratio = growth(last) / math.sqrt(last["growth2"])
        print(f"  growth rate over the exact one {ratio:.5f}")
        checks["growth rate"] = abs(ratio - 1) <= 0.005
    else:
        for name, part in (("velocity", slice(0, 2)), ("field", slice(2, 4))):
            exact, seen = (max(math.hypot(*r[j][part]) for r in last["rows"]) for j in (1, 2))
            print(f"  largest {name} over the exact one {seen / exact:.4f}")
            checks[f"{name} bound"] = seen <= 1.01 * exact
    for c, n in zip(found[1:], SIZES[1:]):
        checks[f"new faces {n}"] = c["changes"] >= 1000
    checks["budgets"] = max(last.get("drift", 1), last["gcl"]) <= 1e-12
    checks["solve"] = max(c["solve"] for c in found) <= 1e-9
    checks["pressure"] = min(c["pressure"] for c in found) > 0
    wrong = [name for name, good in checks.items() if not good]
    print("VERDICT " + (f"FAIL {', '.join(wrong)}" if wrong else "pass"))
    return not wrong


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
    good = [judge(cases, *case) for case in ((1, "through"), (1, "flow"), (2, "through"))]
    pair = [cases.get((1, "through", 16, m)) for m in (192, 384)]
    if all(pair):
        a, b = (c["rows"][-1][3] for c in pair)
        change = max(abs(y / x - 1) for x, y in zip(a, b))
        good.append(change <= 0.10)
        print(f"\nSTEPS largest change {change:.2%}", "pass" if good[-1] else "FAIL")
    else:
        print("\nNO VERDICT steps")
        good.append(False)
    return all(good)


if __name__ == "__main__":
    sys.exit(not main())
