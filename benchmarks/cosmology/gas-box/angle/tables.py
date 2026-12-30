"""Rebuilds the tables of README.md from rows/: `tables.py rules`, `masses`, `limits`, `numbers` or `density`. Needs only the standard library."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "arepo"))
from tables import LIMITS, NUMBERS  # noqa: E402


def read(name, folder=HERE):
    return json.loads((folder / "rows" / f"{name}.json").read_text())


CHECKS = dict(energy_open_over_kinetic=("Energy equation, open part over kinetic energy", "{:.2%}"),
              momentum=("Total momentum over the sum of its sizes", "{:.1e}"),
              gas_mass_change=("Change of the gas mass", "{:.1e}"),
              all_matter_power_vs_dark_alone=("Power of all matter against the run with dark matter alone", "{:.2%}"),
              gas_power_vs_dark_large_waves=("Power of gas against dark matter, k < 0.4 h/Mpc", "{:.2%}"))


def rules():
    runs = [read(f"angled-{n}") for n in (32, 64)]
    for name, (words, form) in CHECKS.items():
        row = [run["checks"][name] for run in runs]
        yield [words, *(form.format(c["value"]) for c in row), form.format(row[0]["limit"])]
    yield ["Repeated steps", *(f"{run['repeated'] / run['steps'][0]:.0%}" for run in runs), "1%"]
    even = [read(f"masses-{n}") for n in (32, 64)]
    yield ["Mean mass of a cell over that of all, by density", *(f"{m['least']:.2f} to {m['most']:.2f}" for m in even), "0.5 to 2"]


def masses():
    """The mean mass of the cells in steps of half a decade that hold at least 1% of the gas in one of the runs."""
    runs = [{row["density"]: row for row in read(name)["rows"]} for name in ("masses-collapsing-32", "masses-32", "masses-collapsing-64", "masses-64")]
    for density in sorted(set().union(*runs)):
        rows = [run.get(density) for run in runs]
        if any(row and row["share"] >= 0.01 for row in rows):
            yield [f"{density:.2g} to {density * 10**0.5:.2g}", *(f"{row['mass']:.2f}" if row and row["share"] >= 0.01 else "" for row in rows)]


def limits():
    new, old = ([read(f"arepo-{n}", folder)["checks"] for n in (64, 32)] for folder in (HERE, HERE.parent / "arepo"))
    for name, words in LIMITS.items():
        first = new[0][name]
        show = f"{first['value']:.1%}"
        yield [words, show if first["passed"] else f"**{show}**", f"{first['limit']:.0%}",
               *(f"{run[name]['value']:.1%}" for run in (old[0], new[1], old[1]))]


def runs64():
    old = read("arepo-64", HERE.parent / "arepo")
    return old["ours"], read("arepo-64")["ours"], old["arepo"]


def numbers():
    for words, value in NUMBERS:
        yield [words, *(value(run) for run in runs64())]


def density():
    """Share and mean temperature of the gas in ranges of density. The rows of `phase` go up by half a decade from 1/100 of the mean."""
    phases = [run["phase"] for run in runs64()]
    middle = [10 ** (-0.75 + 0.5 * k) for k in range(len(phases[0][0]))]
    for low in range(2, 14, 2):
        row = [f"{10 ** (0.5 * low - 2):g} to {10 ** (0.5 * low - 1):g}"]
        for phase in phases:
            mass = [sum(column) for column in zip(phase[low], phase[low + 1])]
            heat = sum(m * t for m, t in zip(mass, middle))
            row.append(f"{sum(mass):.1%} at {heat / sum(mass) / 1e6:.2g}" if sum(mass) > 5e-4 else "")
        yield row


if __name__ == "__main__":
    for row in {"rules": rules, "masses": masses, "limits": limits, "numbers": numbers, "density": density}[sys.argv[1]]():
        print("| " + " | ".join(row) + " |")
