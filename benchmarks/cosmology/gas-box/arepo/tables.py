"""Rebuilds the tables of README.md from rows/: `tables.py limits`, `numbers`, `density` or `halo`. Needs only the standard library."""
import json
import math
import sys
from pathlib import Path

ROWS = Path(__file__).resolve().parent / "rows"
READ = {name: json.loads((ROWS / f"{name}.json").read_text()) for name in ("arepo-32", "arepo-64", "arepo-refined-32")}
LIMITS = dict(power_all="Power of all matter, k below a quarter of the Nyquist wavenumber", power_gas="Power of the gas, k < 0.4 h/Mpc",
              halo_mass="M200 of the largest halo", halo_gas="Its gas over the cosmic share", halo_kelvin="Its temperature",
              kelvin_mean="Mean temperature by mass", halos="Number of halos with at least 100 particles")
NUMBERS = [("Mean temperature by mass, million K", lambda r: f"{r['kelvin_mean'] / 1e6:.2f}"),
           ("Temperature of the median cell, million K", lambda r: f"{r['kelvin_median'] / 1e6:.2f}"),
           ("Gas mass above 100 000 K", lambda r: f"{100 * r['warm_part']:.0f}%"),
           ("Largest halo, M200 in 1e14 Msun/h", lambda r: f"{r['halo']['m200'] / 1e4:.2f}"),
           ("Its temperature, million K", lambda r: f"{r['halo']['kelvin'] / 1e6:.1f}"),
           ("Its gas over the cosmic share", lambda r: f"{100 * r['halo']['gas_part_over_cosmic']:.0f}%"),
           ("Halos with at least 100 particles", lambda r: f"{r['halos']}"),
           ("Cell masses over the mean", lambda r: "{:.2f} to {:.1f}".format(*r["cell_mass_over_mean"]))]


def limits():
    for name, words in LIMITS.items():
        row = [READ[run]["checks"][name] for run in ("arepo-64", "arepo-32", "arepo-refined-32")]
        show = [f"{100 * c['value']:.1f}%" for c in row]
        yield [words, show[0] if row[0]["passed"] else f"**{show[0]}**", f"{100 * row[0]['limit']:.0f}%", *show[1:]]


def numbers():
    for words, value in NUMBERS:
        yield [words, *(value(READ[run][code]) for run in ("arepo-32", "arepo-64") for code in ("ours", "arepo"))]


def density():
    """Share and mean temperature of the gas in ranges of density. The rows of `phase` go up by half a decade from 1/100 of the mean."""
    pair = READ["arepo-64"]["ours"]["phase"], READ["arepo-64"]["arepo"]["phase"]
    middle = [10 ** (-0.75 + 0.5 * k) for k in range(len(pair[0][0]))]
    for low in range(2, 14, 2):
        row = [f"{10 ** (0.5 * low - 2):g} to {10 ** (0.5 * low - 1):g}"]
        for phase in pair:
            mass = [sum(column) for column in zip(phase[low], phase[low + 1])]
            all_mass = sum(mass)
            heat = sum(m * t for m, t in zip(mass, middle))
            row += [f"{100 * all_mass:.1f}%", f"{heat / all_mass / 1e6:.2g}" if all_mass else ""]
        yield row


def halo():
    pair = READ["arepo-64"]["ours"]["halo"], READ["arepo-64"]["arepo"]["halo"]
    ours, theirs = (h["profile"] for h in pair)
    for k, r in enumerate(ours["r"]):
        cells = [f"{r / pair[0]['r200_comoving']:.3f}"]
        for kind in ("gas", "dark"):
            a, b = ours[kind][k], theirs[kind][k]
            cells.append(f"{b / a:.2f}" if a else "")
        yield cells


if __name__ == "__main__":
    for row in {"limits": limits, "numbers": numbers, "density": density, "halo": halo}[sys.argv[1]]():
        print("| " + " | ".join(row) + " |")
