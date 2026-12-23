#!/usr/bin/env python3
"""Print the gauge tables of README.md from the GAP and CHECK rows.

usage: table.py rows/gap.txt        part 3 of PROTOCOL.md, end of the period
       table.py --equal FILE        EQUAL_FIELD.md, largest macro end

Each row starts with WAVE-N-FRAME.
"""

from collections import defaultdict
import math
import sys

SIZES = (8, 16, 32)
CHECKS = (1e-12, 1e-9, 1e-10)  # volume defect, solver residual, mean field


def read(path):
    gaps, worst = defaultdict(list), {}
    with open(path, encoding="utf-8") as rows:
        for line in rows:
            name, kind, *words = line.split()
            wave, n, frame = name.rsplit("-", 2)
            key = wave, frame, int(n)
            if kind == "GAP":
                # The series rows carry the number of the macro interval.
                gaps[key].append([float(w) for w in words[-5:]])
            elif kind == "CHECK":
                seen = worst.setdefault(key, [0.0, 0.0, 0.0])
                worst[key] = [max(a, float(b)) for a, b in zip(seen, words[1:])]
    return gaps, worst


def judge(gaps, worst, equal):
    passed = True
    for wave in ("standing", "travelling"):
        for frame in ("rest", "boosted"):
            runs = [gaps.get((wave, frame, n)) for n in SIZES]
            if not all(runs):
                print(f"NO VERDICT {wave} {frame}")
                passed = False
                continue
            size = [max(row[1] for row in run) for run in runs]
            low, high = (math.log2(a / b) for a, b in zip(size, size[1:]))
            left = runs[2][-1][2]
            good = high >= 1.8 and size[2] <= 0.02 and left >= 0.1
            cells = [wave, frame, *(f"{100 * s:.4f}%" for s in size), f"{low:.2f}", f"{high:.2f}"]
            if equal:
                start = max(run[0][1] / s for run, s in zip(runs, size))
                kept = all(
                    all(v <= limit for v, limit in zip(worst[wave, frame, n], CHECKS))
                    for n in SIZES
                )
                good = good and start <= 0.1 and kept
                cells.append(f"{100 * start:.2f}%")
            passed = passed and good
            cells += ["pass" if good else "**fail**", f"{left:.2f}"]
            print("| " + " | ".join(cells) + " |")
    return passed


if __name__ == "__main__":
    words = sys.argv[1:]
    equal = "--equal" in words
    (name,) = [w for w in words if w != "--equal"]
    sys.exit(not judge(*read(name), equal))
