"""Momentum, energy, entropy, heat and pressure of the plane collapse with 64^3 cells before the fold, in one table.

plane.py    prints the table of README.md. Needs only the standard library.

`rows/plane-*.txt` are the lines that `plane-collapse` printed at each epoch. The profiles are those of ../../shock/rows.
"""

import json
import math
import re
from pathlib import Path

ROWS = Path(__file__).resolve().parent / "rows"
SHOCK = ROWS.parents[2] / "shock" / "rows"
GAMMA, SOUND, PART, BINS = 5 / 3, 1e-3, 0.16, 16


def compressed(a, last=0.5, count=20_000):
    """Heat per mass of gas that is only compressed, between the plane and the shell that began at `last`."""
    cold = SOUND**2 / (GAMMA * (GAMMA - 1))
    shells = ((k + 0.5) / count * last for k in range(count))
    return cold * sum((1 - a * math.cos(2 * math.pi * q)) ** (1 - GAMMA) for q in shells) / count


def main():
    names = ("64-half", "64-half-finer")
    print("| a | Energy from nowhere | Momentum | Heat of all gas | Heat of the innermost 1/16 | Gas below 90% of its entropy | Repeated steps |")
    print("|---:|" + "---:|" * 6)
    for a in (0.5, 0.8, 0.9, 0.95):
        columns = [[] for _ in range(6)]
        for name in names:
            line = next(x for x in (ROWS / f"plane-{name}.txt").read_text().splitlines() if x.startswith(f"a = {a:.2f}:"))
            energy, momentum, again = re.search(r"open (\S+) of kinetic, momentum (\S+), \d+ steps, (\d+) repeated", line).groups()
            row = json.loads((SHOCK / f"{name}.json").read_text())[name][f"{a:.2f}"]
            columns[0].append(f"{float(energy):.3%}")
            columns[1].append(momentum)
            columns[2].append(f"{row['total'] / (PART * compressed(a)) - 1:+.2%}")
            columns[3].append(f"{row['heat'][0] / compressed(a, 0.5 / BINS) - 1:+.2%}")
            columns[4].append(f"{row['too_cold']:.0%}")
            columns[5].append(again)
        print(f"| {a:g} | " + " | ".join(", ".join(column) for column in columns) + " |")


if __name__ == "__main__":
    main()
