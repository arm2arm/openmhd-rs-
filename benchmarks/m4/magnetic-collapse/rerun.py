#!/usr/bin/env python3
"""Compare repeated slab runs with the archived ones: python3 rerun.py rerun-20261227

A repeat agrees if it makes the same number of splits and merges and if each
final error and the least entropy are within 0.1% of the archived value. This
rule was set while the repeats were running, before any final value was seen.
"""

import sys
from pathlib import Path

LIMIT = 1e-3
NAMES = ("density", "velocity", "pressure", "field", "entropy")


def last(rows, word):
    return next((row[1:] for row in reversed(rows) if row and row[0] == word), None)


def read(path):
    rows = [line.split() for line in path.read_text().splitlines()]
    if not last(rows, "END"):
        return None
    values = [float(x) for x in last(rows, "ERROR")[2:6] + last(rows, "ENTROPY")[1:]]
    return values, [int(x) for x in last(rows, "EDITS")[1:4]], last(rows, "STATE")


def main():
    here = Path(__file__).resolve().parent
    good = []
    print("| Repeat | Cells, splits, merges | Largest relative change | Same bits | |")
    print("| --- | --- | ---: | --- | --- |")
    for path in sorted((here / sys.argv[1]).glob("collapse-*.log")):
        new, old = read(path), read(here / "rows" / path.name)
        if new is None:
            print(f"| {path.stem} | incomplete | | | FAIL |")
            good.append(False)
            continue
        change = {n: abs(a / b - 1) for n, a, b in zip(NAMES, new[0], old[0])}
        worst = max(change, key=change.get)
        good.append(new[1] == old[1] and change[worst] <= LIMIT)
        counts = ", ".join(map(str, new[1])) + ("" if new[1] == old[1] else f" (was {old[1]})")
        same = "yes" if new[2] == old[2] else "no"
        print(f"| {path.stem} | {counts} | {change[worst]:.1e} ({worst}) | {same} | {'pass' if good[-1] else 'FAIL'} |")
    return bool(good) and all(good)


if __name__ == "__main__":
    sys.exit(not main())
