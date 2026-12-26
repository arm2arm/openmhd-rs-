"""Rebuilds the tables of README.md: `tables.py checks` or `tables.py numbers`.

The energy, the momentum and the mass of the gas come from the histories, and the two comparisons of the power from the stored
spectra. The other numbers are those that judge.py measured on the final states, which are too large for the repository.
Needs only the standard library.
"""

import json
import math
import sys
from pathlib import Path

ROWS = Path(__file__).resolve().parent / "rows"
BOXES = [32, 64, 128]


def load(n):
    box = json.loads((ROWS / f"box{n}.json").read_text())
    rows = [[float(v) for v in line.split()] for line in (ROWS / f"box{n}-history.tsv").read_text().splitlines()]
    return box, rows[0], rows[-1]


def share(value, digits=0):
    return f"{100 * value:.{digits}f}%"


def checks(n):
    box, first, last = load(n)
    left = lambda row: row[3] + row[4] + row[5] + row[7]
    away = lambda a, b, end: max(abs(p / q - 1) for k, p, q in zip(box["k"], box[a], box[b]) if k < end)
    values = [
        abs(left(last) - left(first)) / last[5],
        last[9],
        abs(last[8] / first[8] - 1),
        away("power_all", "power_dark_alone", 0.25 * math.pi * n / 50),
        away("power_gas", "power_dark", 0.4),
    ]
    for found, stored in zip(values, box["checks"].values()):
        if not math.isclose(found, stored["value"], rel_tol=1e-6, abs_tol=1e-15) or not found <= stored["limit"]:
            raise SystemExit(f"{n}³: {found} is not the stored {stored}")
    small = lambda v: f"{v:.1e}".replace("e-0", "e-") if v else "0"
    return [share(values[0], 2), small(values[1]), small(values[2]), share(values[3], 1), share(values[4], 1)]


def numbers(n):
    box, _, last = load(n)
    assert last[2] == box["repeated"] == 0 and last[1] == box["steps"][0]
    halo, alone = box["halo"], box["halo_dark_alone"]
    mass = lambda h: f"{h['m200'] / 1e4:.2f}e14"
    low, high = box["cell_mass_over_mean"]
    return [f"{box['steps'][0]:,}".replace(",", " "), f"{box['kelvin_mass_weighted'] / 1e6:.2f}", f"{box['kelvin_median'] / 1e6:.2f}",
            share(box["warm_part"]), mass(halo), mass(alone), f"{halo['kelvin'] / 1e6:.1f}", share(halo["gas_part_over_cosmic"]),
            f"{low:.2f} to {high:.0f}"]


TABLES = {
    "checks": (checks, [
        ("Energy equation, open part over kinetic energy", "2%"), ("Total momentum over the sum of its sizes", "1e-6"),
        ("Change of the gas mass", "1e-10"), ("Power of all matter against the run with dark matter alone", "2%"),
        ("Power of gas against dark matter, k < 0.4 h/Mpc", "5%")]),
    "numbers": (numbers, [(name,) for name in (
        "Steps, none repeated", "Mean temperature by mass, million K", "Temperature of the median cell, million K",
        "Gas mass above 100 000 K", "Largest halo, M200 in Msun/h", "The same with dark matter alone",
        "Its temperature, million K", "Its gas over the cosmic share", "Cell masses over the mean")]),
}

if __name__ == "__main__":
    make, names = TABLES[sys.argv[1]]
    for name, *values in zip(names, *map(make, BOXES)):
        print("| " + " | ".join([name[0], *values, *name[1:]]) + " |")
