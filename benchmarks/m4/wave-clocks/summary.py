#!/usr/bin/env python3
"""Apply PROTOCOL.md. Logs are named magnetic-MOTION-adaptive-N-INTERVALS-3-mixed-rP.log
for P processes.

usage: summary.py DIRECTORY EQUAL_CLOCK_DIRECTORY
"""

import importlib.util
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("equal", HERE.parent / "jeans-refinement/summary.py")
equal = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(equal)

NAME = re.compile(r"magnetic-(through|flow)-adaptive-(\d+)-(\d+)-3-mixed-r(\d+)\.log")


def read(path):
    case = equal.read(path)
    case["clocks"] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        word = line.split()
        if word and word[0] == "CLOCKS":
            case["clocks"].append(tuple(map(int, word[2:])))
        elif word and word[0] == "STATE":
            case["state"] = word[1]
    return case


def quarters(rows, column):
    """Growth of a running count in each quarter of the run."""
    n = len(rows) - 1
    marks = [rows[k * n // 4][column] for k in range(5)]
    return [b - a for a, b in zip(marks, marks[1:])]


def judge(cases, reference, motion):
    print(f"\n{motion}")
    found = []
    for n in equal.SIZES:
        # Several processes, so that cells have owners to change.
        runs = {p: c for (m, k, i, p), c in cases.items() if (m, k, i) == (motion, n, 2 * n)}
        if max(runs, default=1) == 1:
            print(f"NO VERDICT {n}³ is missing")
            return False
        found.append(runs[max(runs)])
    other = reference.get(("magnetic", motion, "adaptive", 32, 128))
    if not other:
        print("NO VERDICT equal clocks are missing")
        return False
    checks = {}
    for name in equal.NAMES:
        errors = [c["errors"][name] for c in found]
        order, ratio = equal.slope(errors), errors[-1] / other["errors"][name]
        print(f"  {name}: order {order:.3f}, finest {errors[-1]:.3%}, over equal clocks {ratio:.3f}")
        checks[f"{name} order"] = order >= 1.8
        checks[f"{name} size"] = errors[-1] <= 0.02
        if name != "energy":
            checks[f"{name} ratio"] = ratio <= 1.10
    for c, n in zip(found, equal.SIZES):
        done, possible = c["clocks"][-1][:2]
        changed, handed = quarters(c["clocks"], 3), quarters(c["clocks"], 6)
        print(
            f"  {n}³: {done / possible:.1%} of the cell steps, per quarter {changed} faces changed "
            f"next to waiting cells and {handed} waiting cells changed owners"
        )
        checks[f"clocks {n}"] = done <= 0.85 * possible
        if n > 8:
            checks[f"events {n}"] = min(changed + handed) > 0
        checks[f"budgets {n}"] = max(c["drift"], c["gcl"]) <= 1e-12
        checks[f"solve {n}"] = c["solve"] <= 1e-9
        checks[f"positive {n}"] = min(c["density"], c["pressure"]) > 0
        if motion == "through":
            checks[f"sustained {n}"] = all(a > 0 for a, _ in equal.quarters(c["edits"]))
    wrong = [name for name, good in checks.items() if not good]
    print("VERDICT " + (f"FAIL {', '.join(wrong)}" if wrong else "pass"))
    return not wrong


def main():
    cases, reference = {}, {}
    for path in Path(sys.argv[1]).glob("*.log"):
        if match := NAME.fullmatch(path.name):
            case = read(path)
            if case["end"]:
                cases[(match[1], *map(int, match.groups()[1:]))] = case
    for path in Path(sys.argv[2]).glob("*.log"):
        if match := equal.NAME.fullmatch(path.name):
            case = equal.read(path)
            if case["end"]:
                reference[(*match.groups()[:3], int(match[4]), int(match[5]))] = case
    names = " | ".join(name.capitalize() for name in equal.NAMES)
    print(f"| Sites | N | Intervals | Processes | {names} | Cell steps | Restarts | Handed over | Waiting |")
    print("| --- |" + " ---: |" * (len(equal.NAMES) + 7))
    for key in sorted(cases):
        c = cases[key]
        done, possible, _, _, restarts, sent, waiting, _ = c["clocks"][-1]
        row = [f"{100 * c['errors'][n]:.3f}%" for n in equal.NAMES]
        tail = [f"{done / possible:.1%}", restarts, sent, waiting]
        print("| " + " | ".join(map(str, [*key, *row, *tail])) + " |")
    good = [judge(cases, reference, motion) for motion in ("through", "flow")]
    states = [cases.get(("through", 16, 32, p), {}).get("state") for p in (1, 2, 4)]
    good.append(states[0] is not None and len(set(states)) == 1)
    print("\nPROCESSES", "pass" if good[-1] else f"FAIL or missing {states}")
    pair = [cases.get(("through", 16, m, 2)) for m in (32, 64)]
    if all(pair):
        change = {n: abs(pair[1]["errors"][n] / pair[0]["errors"][n] - 1) for n in equal.NAMES}
        worst = max(change, key=change.get)
        good.append(change[worst] <= 0.10)
        print(f"STEPS largest change {change[worst]:.2%} ({worst})", "pass" if good[-1] else "FAIL")
    else:
        print("NO VERDICT steps")
        good.append(False)
    return all(good)


if __name__ == "__main__":
    sys.exit(not main())
