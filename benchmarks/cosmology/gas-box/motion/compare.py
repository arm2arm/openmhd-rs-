"""Rebuilds the tables of README.md and checks the rules of PROTOCOL.md: `compare.py rules` or `compare.py numbers`.

Reads what ../judge.py measured on the final states, which are too large for the repository. Needs only the standard library.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = ["flow-32", "collapsing-32", "flow-64", "collapsing-64"]
READ = {name: json.loads((HERE / "rows" / f"{name}.json").read_text()) for name in RUNS}
OLDER = json.loads((HERE.parent / "rows" / "box64.json").read_text())

NUMBERS = [
    ("Mean temperature by mass, million K", lambda r: r["kelvin_mass_weighted"] / 1e6, 3),
    ("Temperature of the median cell, million K", lambda r: r["kelvin_median"] / 1e6, 4),
    ("Gas mass above 100 000 K, %", lambda r: 100 * r["warm_part"], 2),
    ("Largest halo, M200 in 1e14 Msun/h", lambda r: r["halo"]["m200"] / 1e4, 3),
    ("Its temperature, million K", lambda r: r["halo"]["kelvin"] / 1e6, 2),
    ("Its gas over the cosmic share, %", lambda r: 100 * r["halo"]["gas_part_over_cosmic"], 1),
]


def rules():
    """The limits of stage 2 and the repeated steps, one column for each run."""
    names = ["Energy equation, open part over kinetic energy", "Total momentum over the sum of its sizes", "Change of the gas mass",
             "Power of all matter against the run with dark matter alone", "Power of gas against dark matter, k < 0.4 h/Mpc"]
    checks = [list(READ[run]["checks"].values()) for run in RUNS]
    for name, row in zip(names, zip(*checks)):
        if not all(c["value"] <= c["limit"] for c in row):
            raise SystemExit(f"over the limit: {name}")
        show = (lambda v: f"{v:.1e}") if row[0]["limit"] < 1e-3 else (lambda v: f"{100 * v:.2f}%")
        yield [name, *(show(c["value"]) for c in row), show(row[0]["limit"])]
    repeated = [READ[run]["repeated"] / READ[run]["steps"][0] for run in RUNS]
    if max(repeated) > 0.01:
        raise SystemExit("too many repeated steps")
    yield ["Repeated steps", *(f"{100 * part:.0f}%" for part in repeated), "1%"]


def numbers():
    """The six numbers of the third rule. The last column compares two runs with Flow."""
    for name, value, digits in NUMBERS:
        found = [value(READ[run]) for run in RUNS]
        motion, grid = found[3] - found[2], found[2] - found[0]
        if not abs(motion) < abs(grid):
            raise SystemExit(f"the motions differ by more than the grids: {name}")
        signed = [motion, grid, value(OLDER) - found[2]]
        yield [name, *(f"{v:.{digits}f}" for v in found), *(f"{v:+.{digits}f}" for v in signed)]


if __name__ == "__main__":
    for row in {"rules": rules, "numbers": numbers}[sys.argv[1]]():
        print("| " + " | ".join(row) + " |")
