"""Stress, energy balance and mean Q of the turbulence runs. See PROTOCOL.md.

judge.py OUT.json FOLDER...    each folder is named GAMMA-TAU-CELLS-SEED, with 53 for 5/3
"""

import json
import sys
from pathlib import Path

import numpy as np

SPAN = (200.0, 600.0)
LIMITS = {"gap": 0.10, "stored": 0.10, "alpha": 0.10, "open": 1e-10, "repeated": 0.05}


def measure(rows, gamma, tau, first, last):
    """Averages between two times. All integrals use the trapezoidal rule."""
    row = rows[(rows["t"] >= first) & (rows["t"] <= last)]
    if len(row) < 2 or row["t"][0] != first or row["t"][-1] != last:
        return None
    stress = row["reynolds"] + row["gravity"] + row["viscous"]
    energy = row["pressure"] / (gamma - 1) + row["kinetic"] + row["potential"]
    length = last - first

    def mean(values):
        return float(np.trapezoid(values, row["t"]) / length)

    lost = float(row["cooled"][-1] - row["cooled"][0])
    stored = float(energy[-1] - energy[0]) / lost
    steady = 4 / (9 * gamma * (gamma - 1) * tau)
    alpha = 2 * mean(stress) / (3 * gamma * mean(row["pressure"]))
    return {
        "alpha": alpha,
        "alpha_over_steady": alpha / steady,
        "q": mean(row["q"]),
        "stored": stored,
        "gap": 1.5 * mean(stress) * length / lost - 1 - stored,
        "gravity_over_reynolds": mean(row["gravity"]) / mean(row["reynolds"]),
        "kinetic": mean(row["kinetic"]),
        "pressure": mean(row["pressure"]),
        "densest": float(row["rho_max"].max()),
    }


def judge(folder):
    gamma, tau, cells, seed = Path(folder).name.split("-")
    ratio = {"2": 2.0, "53": 5 / 3}[gamma]
    rows = np.genfromtxt(Path(folder) / "history.tsv", names=True)
    first, last = SPAN
    quarter = (last - first) / 4
    whole = measure(rows, ratio, float(tau), first, last)
    parts = [measure(rows, ratio, float(tau), first + k * quarter, first + (k + 1) * quarter) for k in range(4)]
    out = {
        "gamma": gamma,
        "tau": float(tau),
        "cells": int(cells),
        "seed": int(seed),
        "end": float(rows["t"][-1]),
        "steps": int(rows["steps"][-1]),
        "repeated": float(rows["halved"][-1] / rows["steps"][-1]),
        "open": float(rows["open"].max()),
        "whole": whole,
        "quarters": parts,
    }
    if whole is None or None in parts:
        out["checks"] = {"complete": False}
        return out
    out["checks"] = {
        "complete": True,
        "gap": abs(whole["gap"]) <= LIMITS["gap"],
        "gap_quarters": all(abs(part["gap"]) <= LIMITS["gap"] for part in parts),
        "stored": abs(whole["stored"]) <= LIMITS["stored"],
        "alpha": abs(whole["alpha_over_steady"] - 1) <= LIMITS["alpha"],
        "open": out["open"] <= LIMITS["open"],
        "repeated": out["repeated"] <= LIMITS["repeated"],
    }
    return out


def between(runs):
    """The limits of the mean Q, for the runs that are there."""
    q = {(r["gamma"], r["tau"], r["cells"]): r["whole"]["q"] for r in runs if r["seed"] == 1 and r["whole"]}
    checks = {}
    for (gamma, tau, cells), value in sorted(q.items()):
        name = f"{gamma}-{tau:g}-{cells}"
        if tau == 10 and gamma == "2":
            checks[f"{name} Q"] = 1.7 <= value <= 2.3
        if tau == 50:
            checks[f"{name} Q"] = 2.55 <= value <= 3.45
        ends = [q.get(("2", end, cells)) for end in (10.0, 50.0)]
        if tau == 20 and None not in ends:
            checks[f"{name} Q"] = ends[0] <= value <= ends[1]
        if cells == 512 and (gamma, tau, 256) in q:
            checks[f"{gamma}-{tau:g} grids"] = abs(value / q[gamma, tau, 256] - 1) <= 0.10
    return checks


def main():
    runs = [judge(folder) for folder in sys.argv[2:]]
    pairs = between(runs)
    Path(sys.argv[1]).write_text(json.dumps({"runs": runs, "between": pairs}, indent=1) + "\n")
    print("run             end    alpha  /steady     Q  stored     gap  worst quarter  grav/Reyn  densest  failed")
    for r in runs:
        name = f"{r['gamma']}-{r['tau']:g}-{r['cells']}-{r['seed']}"
        if not r["whole"]:
            print(f"{name:14}{r['end']:5.0f}  not finished")
            continue
        w = r["whole"]
        worst = max((part["gap"] for part in r["quarters"]), key=abs)
        failed = [key for key, good in r["checks"].items() if not good]
        print(
            f"{name:14}{r['end']:5.0f} {w['alpha']:8.4f} {w['alpha_over_steady']:8.3f} {w['q']:5.2f} {w['stored']:+7.3f}"
            f" {w['gap']:+7.3f} {worst:+14.3f} {w['gravity_over_reynolds']:10.2f} {w['densest']:8.1f}  {' '.join(failed) or '-'}"
        )
    for name, good in pairs.items():
        print(f"{name}: {'holds' if good else 'FAILS'}")


if __name__ == "__main__":
    main()
