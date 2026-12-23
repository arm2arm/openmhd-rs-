#!/usr/bin/env python3
"""Apply PROTOCOL.md to logs named KIND-MOTION-N-INTERVALS.log.

usage: summary.py DIRECTORY
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"(gas|magnetic)-(fixed|flow|shear)-(\d+)-(\d+)\.log")
SIZES = (8, 16, 32)
ERRORS = ("density", "velocity", "pressure", "field", "displacement", "particle velocity")


def read(path):
    case = {"momentum": 0.0, "mass": 0.0, "end": False}
    for line in path.read_text().splitlines():
        word = line.split()
        if not word:
            continue
        if word[0] == "ERROR":
            case["errors"] = dict(zip(ERRORS, map(float, word[3:])))
        elif word[0] == "BUDGET":
            energy, potential, momentum, mass = map(float, word[2:6])
            case["energy"] = abs(energy / potential) if potential else 0.0
            case["momentum"] = max(case["momentum"], momentum)
            case["mass"] = max(case["mass"], mass)
            case["born"], case["died"] = int(word[6]), int(word[7])
        elif word[0] == "CHECK":
            case["gcl"], case["solve"], case["density"], case["pressure"] = map(float, word[1:])
        elif word[0] == "END":
            case["end"] = True
    if case["end"]:
        case["errors"]["energy"] = case["energy"]
    return case


def slope(errors):
    """Least-squares order over SIZES."""
    x = [-math.log(n) for n in SIZES]
    y = [math.log(e) for e in errors]
    a, b = sum(x) / len(x), sum(y) / len(y)
    return sum((u - a) * (v - b) for u, v in zip(x, y)) / sum((u - a) ** 2 for u in x)


def main():
    cases = {}
    for path in Path(sys.argv[1]).glob("*.log"):
        if match := NAME.fullmatch(path.name):
            case = read(path)
            if case["end"]:
                cases[(match[1], match[2], int(match[3]), int(match[4]))] = case
    names = (*ERRORS, "energy")
    print("| Wave | Sites | N | Intervals | " + " | ".join(n.capitalize() for n in names) + " | Born | Died |")
    print("| --- | --- |" + " ---: |" * (len(names) + 4))
    for key in sorted(cases):
        c = cases[key]
        row = " | ".join(f"{100 * c['errors'][n]:.3f}%" for n in names)
        print("| " + " | ".join(map(str, key)) + f" | {row} | {c['born']} | {c['died']} |")
    failed = 0
    for kind in ("gas", "magnetic"):
        for motion in ("flow", "shear"):
            found = [cases.get((kind, motion, n, 4 * n)) for n in SIZES]
            if not all(found):
                print(f"\nNO VERDICT {kind} {motion}")
                continue
            print(f"\n{kind} {motion}")
            checks = {}
            for name in names:
                errors = [c["errors"][name] for c in found]
                if name == "field" and kind == "gas":
                    continue
                order = slope(errors)
                print(f"  {name}: order {order:.3f}, finest {errors[-1]:.3%}")
                checks[f"{name} order"] = order >= 1.8
                checks[f"{name} size"] = errors[-1] <= 0.02
            for c, n in zip(found, SIZES):
                checks[f"budgets {n}"] = max(c["momentum"], c["mass"], c["gcl"]) <= 1e-12
                checks[f"solve {n}"] = c["solve"] <= 1e-9
                checks[f"positive {n}"] = min(c["density"], c["pressure"]) > 0
            wrong = [name for name, good in checks.items() if not good]
            failed += bool(wrong)
            print("VERDICT " + (f"FAIL {', '.join(wrong)}" if wrong else "pass"))
    pair = [cases.get(("magnetic", "flow", 16, m)) for m in (64, 128)]
    if all(pair):
        change = {n: abs(pair[1]["errors"][n] / pair[0]["errors"][n] - 1) for n in names}
        worst = max(change, key=change.get)
        failed += change[worst] > 0.10
        print(f"\nSTEPS largest change {change[worst]:.2%} ({worst})", "FAIL" if change[worst] > 0.10 else "pass")
    else:
        print("\nNO VERDICT steps")
    return failed


if __name__ == "__main__":
    sys.exit(bool(main()))
