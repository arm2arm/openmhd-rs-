#!/usr/bin/env python3
"""Compares the measures of dust.py with the limits of PROTOCOL.md.

    check.py OUT.json MEASURES.json FOLDER...

MEASURES.json comes from dust.py for the same folders, in the same order. Each folder also has the `history.tsv` of its run
with one row for each time.
"""
import json
import sys
from math import log
from pathlib import Path

FINE = [(0.147, 0.306), (0.232, 0.444), (0.386, 0.705), (0.491, 0.875), (0.599, 1.019)]
COARSE = [(0.097, 0.306), (0.135, 0.444), (0.184, 0.705), (0.222, 0.875)]
SLOPE = (-0.65, -0.20)
MODEL, MASS, OPEN, REPEATED = 0.20, 1e-6, 1e-10, 0.05
FC, S = 1.3, 2.77  # Eq. 24 of Riols et al. (2020)


def settled(stokes, height, diffusion):
    """Eq. 24: the height of the grains over that of the gas."""
    return (1 + stokes * FC * (S + 1) * height**2 / diffusion) ** -0.5 if diffusion > 0 else float("nan")


def budget(folder):
    """The worst open budget and the share of repeated steps."""
    head, *rows = [line.split("\t") for line in (Path(folder) / "history.tsv").read_text().splitlines()]
    worst = max(abs(float(row[head.index("open")])) for row in rows)
    return worst, float(rows[-1][head.index("halved")]) / float(rows[-1][head.index("steps")])


def main():
    runs, lines = json.loads(Path(sys.argv[2]).read_text()), []

    def check(what, value, low, high):
        lines.append(dict(what=what, value=value, low=low, high=high, holds=low <= value <= high))

    assert len(runs) == len(sys.argv[3:])
    for run, folder in zip(runs, sys.argv[3:]):
        assert run["name"] == Path(folder).name and (run["first"], run["last"]) == (120, 250)
        ratio = [g["ratio"] for g in run["grains"]]
        for g, (low, high) in zip(run["grains"], FINE if run["columns"] == 128 else COARSE):
            check(f"{run['name']} Hd/Hg at St = 1/{1 / g['stokes']:.0f}", g["ratio"], low, high)
        for k in range(len(ratio) - 1):
            check(f"{run['name']} Hd/Hg of size {k + 2} over that of size {k + 1}", ratio[k + 1] / ratio[k], 1 + 1e-12, float("inf"))
        check(f"{run['name']} change of the mass of grains", max(g["mass"] for g in run["grains"]), 0, MASS)
        worst, repeated = budget(folder)
        check(f"{run['name']} budgets of the gas", worst, 0, OPEN)
        check(f"{run['name']} repeated steps", repeated, 0, REPEATED)
    fine = [run for run in runs if run["columns"] == 128]
    coarse = [run for run in runs if run["columns"] == 64]
    for run in fine:
        grains = run["grains"]
        for k in range(4):
            mean = sum(other["grains"][k]["ratio"] for other in coarse) / len(coarse)
            check(f"Hd/Hg at St = 1/{1 / grains[k]['stokes']:.0f}, fine grid over coarse", grains[k]["ratio"] / mean, 1 + 1e-12, float("inf"))
        slope = log(grains[0]["ratio"] / grains[1]["ratio"]) / log(grains[0]["stokes"] / grains[1]["stokes"])
        check("slope of Hd/Hg from St = 1/15 to 1/6", slope, *SLOPE)
        for g in grains[2:4]:
            model = settled(g["stokes"], run["gas"]["height"], g["diffusion"])
            check(f"Hd/Hg over Eq. 24 at St = 1/{1 / g['stokes']:.0f}", g["ratio"] / model, 1 - MODEL, 1 + MODEL)
    Path(sys.argv[1]).write_text(json.dumps(dict(complete=len(fine) == 1 and len(coarse) == 2, lines=lines), indent=1).replace("Infinity", "null") + "\n")
    for line in lines:
        print(f"{'holds' if line['holds'] else 'FAILS'}  {line['what']:52} {line['value']:10.4g}   {line['low']:.4g} to {line['high']:.4g}")
    print(f"{sum(line['holds'] for line in lines)} of {len(lines)} hold")


if __name__ == "__main__":
    main()
