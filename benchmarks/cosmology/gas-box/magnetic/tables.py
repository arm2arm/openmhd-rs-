#!/usr/bin/env python3
"""tables.py {own|arepo|frozen} : the tables of README.md, from rows/."""
import json
import pathlib
import sys

ROWS = pathlib.Path(__file__).resolve().parent / "rows"
ANGLED = ROWS.parent.parent / "angle" / "rows"
FACTOR = [(1.0, 1.25), (10.0, 1.6), (300.0, 2.0), (1e9, 3.0)]


def load(name):
    return json.loads((ROWS / name).read_text())


def pair(side):
    ours, other = load(f"field-{side}.json").values()
    return ours, other


def last(path):
    return [float(x) for x in path.read_text().splitlines()[-1].split("\t")]


def verdict(holds):
    return "yes" if holds else "**no**"


def own():
    print("| Quantity | 32³ | 64³ | Limit | Holds |\n|---|---:|---:|---:|---|")
    runs = [last(ROWS / f"magnetic-{n}-history.tsv") for n in (32, 64)]
    bare = [last(ANGLED / f"angled-{n}-history.tsv") for n in (32, 64)]
    boxes = [json.loads((ANGLED / f"angled-{n}.json").read_text())["halo"]["m200"] for n in (32, 64)]
    halos = [pair(n)[0]["halo"]["m200"] for n in (32, 64)]
    first = [[float(x) for x in (ROWS / f"magnetic-{n}-history.tsv").read_text().splitlines()[k].split("\t")]
             for n in (32, 64) for k in range(3) if (ROWS / f"magnetic-{n}-history.tsv").read_text().splitlines()[k][0].isdigit()][::3]
    lines = [("Heat against the box without a field", [abs(r[3] / b[3] - 1) for r, b in zip(runs, bare)], 0.01),
             ("Mass of the largest halo against the same", [abs(a / b - 1) for a, b in zip(halos, boxes)], 0.01),
             ("Energy equation, open part over kinetic energy", [abs(r[4] / r[5]) for r in runs], 0.02)]
    # Energy of the field, growth, work on the gas, heat to and from the gas.
    sums = [r[21] - r[22] - r[23] + r[24] + s[20] for r, s in zip(runs, first)]
    lines.append(("Energy of the field against its account", [abs(s / r[20] - 1) for s, r in zip(sums, runs)], 0.03))
    for name, values, limit in lines:
        print(f"| {name} | " + " | ".join(f"{v:.2%}" for v in values) + f" | {limit:.0%} | {verdict(max(values) <= limit)} |")
    mass = [abs(r[8] / s[8] - 1) for r, s in zip(runs, first)]
    print("| Change of the gas mass | " + " | ".join(f"{v:.0e}" for v in mass) + f" | 1e-10 | {verdict(max(mass) <= 1e-10)} |")
    low, high = pair(32)[0]["bins"], pair(64)[0]["bins"]
    thin = [abs(a["field"][1] / b["field"][1] - 1) for a, b in zip(high, low) if a["over"][1] < 1.01]
    print(f"| Largest change of the median field from 32³ to 64³ below the mean density | | {max(thin):.0%} | 25% | {verdict(max(thin) <= 0.25)} |")


def arepo():
    print("| | This program | AREPO | Factor | Limit | Holds |\n|---|---:|---:|---:|---:|---|")
    ours, other = pair(64)
    rows = []
    for a, b in zip(ours["bins"], other["bins"]):
        if min(a["cells"], b["cells"]) >= 100:
            middle = (a["over"][0] * a["over"][1]) ** 0.5
            limit = next(factor for top, factor in FACTOR if middle < top)
            rows.append((f"Density {a['over'][0]:.2g} to {a['over'][1]:.2g}", a["field"][1], b["field"][1], limit))
    rows.append(("Mean by volume", ours["volume_mean"], other["volume_mean"], 1.25))
    rows.append(("Mean by mass in the largest halo", ours["halo"]["mass_mean"], other["halo"]["mass_mean"], 4.0))
    for name, a, b, limit in rows:
        factor = max(a / b, b / a)
        print(f"| {name} | {a:.3g} | {b:.3g} | {factor:.2f} | {limit} | {verdict(factor <= limit)} |")


def frozen():
    print("| Density over the mean | Exact, 32³ | This program | AREPO | Exact, 64³ | This program | AREPO |\n|---|" + "---:|" * 6)
    for k in range(3):
        cells = []
        for side in (32, 64):
            ours, other = pair(side)
            cells += [load(f"frozen-{side}.json")[k]["field"][1], ours["bins"][k]["field"][1], other["bins"][k]["field"][1]]
        low, high = load("frozen-64.json")[k]["over"]
        print(f"| {low:.2g} to {high:.2g} | " + " | ".join(f"{x:.2f}" for x in cells) + " |")


if __name__ == "__main__":
    {"own": own, "arepo": arepo, "frozen": frozen}[sys.argv[1]]()
