#!/usr/bin/env python3
"""Apply PROTOCOL.md to logs named KIND-MOTION-MESH-N-INTERVALS-LEVEL.log.

usage: summary.py DIRECTORY
"""

import math
import re
import sys
from pathlib import Path

NAME = re.compile(r"(gas|magnetic)-(through|flow)-(kept|adaptive)-(\d+)-(\d+)-(\d+)\.log")
SIZES = (8, 16, 32)
ERRORS = ("density", "velocity", "pressure", "field", "displacement", "particle velocity")
NAMES = (*ERRORS, "energy")
CASES = (("magnetic", "through"), ("gas", "through"), ("magnetic", "flow"))


def read(path):
    case = {"edits": [], "drift": 0.0, "end": False}
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.split()
        if not word:
            continue
        if word[0] == "ERROR":
            case["errors"] = dict(zip(ERRORS, map(float, word[3:])))
        elif word[0] == "BUDGET":
            energy, potential = float(word[2]), float(word[3])
            case["energy"] = abs(energy / potential) if potential else 0.0
            case["jump"] = (float(word[4]) + float(word[5])) / potential if potential else 0.0
            case["drift"] = max(case["drift"], float(word[6]), float(word[7]))
        elif word[0] == "EDITS":
            case["cells"] = int(word[2])
            case["edits"].append(tuple(map(int, word[3:5])))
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


def quarters(edits):
    """Splits and merges in each quarter of the run."""
    n = len(edits) - 1
    marks = [edits[k * n // 4] for k in range(5)]
    return [(b[0] - a[0], b[1] - a[1]) for a, b in zip(marks, marks[1:])]


def judge(cases, kind, motion):
    found = [cases.get((kind, motion, "adaptive", n, 4 * n)) for n in SIZES]
    kept = cases.get((kind, motion, "kept", 32, 128))
    if not all(found) or not kept:
        print(f"\nNO VERDICT {kind} {motion}")
        return False
    print(f"\n{kind} {motion}")
    checks = {}
    for name in NAMES:
        if name == "field" and kind == "gas":
            continue
        errors = [c["errors"][name] for c in found]
        order, ratio = slope(errors), errors[-1] / kept["errors"][name]
        print(f"  {name}: order {order:.3f}, finest {errors[-1]:.3%}, over the kept mesh {ratio:.3f}")
        checks[f"{name} order"] = order >= 1.8
        checks[f"{name} size"] = errors[-1] <= 0.02
        if name != "energy":
            checks[f"{name} ratio"] = ratio <= 1.25
    for c, n in zip(found, SIZES):
        rows = quarters(c["edits"])
        print(f"  {n}³: splits and merges per quarter " + ", ".join(f"{a}+{b}" for a, b in rows))
        checks[f"budgets {n}"] = max(c["drift"], c["gcl"]) <= 1e-12
        checks[f"solve {n}"] = c["solve"] <= 1e-9
        checks[f"positive {n}"] = min(c["density"], c["pressure"]) > 0
        if motion == "through":
            checks[f"sustained {n}"] = (
                all(a > 0 for a, _ in rows)
                and rows[2][1] + rows[3][1] > 0
                and sum(c["edits"][-1]) >= 0.2 * n**3
            )
    wrong = [name for name, good in checks.items() if not good]
    print("VERDICT " + (f"FAIL {', '.join(wrong)}" if wrong else "pass"))
    return not wrong


def main():
    cases = {}
    for path in Path(sys.argv[1]).glob("*.log"):
        if match := NAME.fullmatch(path.name):
            case = read(path)
            if case["end"]:
                key = (match[1], match[2], match[3], int(match[4]), int(match[5]))
                cases[key] = case
    print("| Wave | Sites | Mesh | N | Intervals | " + " | ".join(n.capitalize() for n in NAMES), end="")
    print(" | Splits | Merges | Cells |")
    print("| --- | --- | --- |" + " ---: |" * (len(NAMES) + 5))
    for key in sorted(cases):
        c = cases[key]
        row = [f"{100 * c['errors'][n]:.3f}%" for n in NAMES]
        cells = [*map(str, key), *row, *map(str, c["edits"][-1]), str(c["cells"])]
        print("| " + " | ".join(cells) + " |")
    good = [judge(cases, *case) for case in CASES]
    pair = [cases.get(("magnetic", "through", "adaptive", 16, m)) for m in (64, 128)]
    if all(pair):
        change = {n: abs(pair[1]["errors"][n] / pair[0]["errors"][n] - 1) for n in NAMES}
        worst = max(change, key=change.get)
        good.append(change[worst] <= 0.10)
        print(f"\nSTEPS largest change {change[worst]:.2%} ({worst})", "pass" if good[-1] else "FAIL")
    else:
        print("\nNO VERDICT steps")
        good.append(False)
    return all(good)


if __name__ == "__main__":
    sys.exit(not main())
