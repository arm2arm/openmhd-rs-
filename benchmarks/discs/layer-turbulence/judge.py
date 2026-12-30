"""Stress, energy balance and mean Q of the runs with layers. See PROTOCOL.md.

judge.py OUT.json FOLDER...    each folder is named TAU-NX-NZ-SEED
"""

import json
import sys
from pathlib import Path

import numpy as np

GAMMA = 5 / 3
SPAN = (200.0, 600.0)
SAME = {"gap": 0.10, "stored": 0.10, "floor": 0.01, "moved": 0.02}
ALPHA = {128: 0.10, 64: 0.15}
Q = {128: (1.12, 1.36), 64: (1.03, 1.25)}
SHARE = (0.59, 0.82)


def measure(rows, tau, first, last):
    """Averages between two times. All integrals use the trapezoidal rule."""
    row = rows[(rows["t"] >= first) & (rows["t"] <= last)]
    if len(row) < 2 or row["t"][0] != first or row["t"][-1] != last:
        return None
    length = last - first

    def mean(values):
        return float(np.trapezoid(values, row["t"]) / length)

    def change(values):
        return float(values[-1] - values[0])

    stress = mean(row["reynolds"] + row["gravity"])
    heat = row["pressure"] / (GAMMA - 1)
    lost = change(row["cooled"])
    stored = change(heat + row["kinetic"] + row["potential"]) / lost
    floor = change(row["lifted"] + row["uplift"]) / lost
    alpha = 2 * stress / (3 * GAMMA * mean(row["pressure"]))
    return {
        "alpha": alpha,
        "alpha_over_steady": alpha * 9 * GAMMA * (GAMMA - 1) * tau / 4,
        "q": mean(row["q"]),
        "gravity_share": mean(row["gravity"]) / stress,
        "kinetic_over_heat": mean(row["kinetic"]) / mean(heat),
        "stored": stored,
        "floor": floor,
        "gap": 1.5 * stress * length / lost + floor - 1 - stored,
        "moved": change(row["moved"]),
        "top": mean(row["top"]),
        "densest": float(row["rho_max"].max()),
    }


def judge(folder):
    first, last = SPAN
    tau, nx, nz, seed = (int(word) for word in Path(folder).name.split("-"))
    rows = np.genfromtxt(Path(folder) / "history.tsv", names=True)
    middle = (first + last) / 2
    whole = measure(rows, tau, first, last)
    out = {
        "tau": tau,
        "cells": [nx, nx, nz],
        "seed": seed,
        "end": float(rows["t"][-1]),
        "steps": int(rows["steps"][-1]),
        "repeated": float(rows["halved"][-1] / rows["steps"][-1]),
        "open": float(rows["open"].max()),
        "whole": whole,
        "halves": [measure(rows, tau, first, middle), measure(rows, tau, middle, last)],
        "checks": {"complete": whole is not None},
    }
    if whole:
        checks = {name: abs(whole[name]) <= limit for name, limit in SAME.items()}
        checks["alpha"] = abs(whole["alpha_over_steady"] - 1) <= ALPHA[nx]
        checks["open"] = out["open"] <= 1e-10
        checks["repeated"] = out["repeated"] <= 0.05
        if tau == 20:
            checks["q"] = Q[nx][0] <= whole["q"] <= Q[nx][1]
            checks["gravity_share"] = SHARE[0] <= whole["gravity_share"] <= SHARE[1]
        out["checks"].update(checks)
    return out


def main():
    runs = [judge(folder) for folder in sys.argv[2:]]
    q = {r["tau"]: r["whole"]["q"] for r in runs if r["cells"][0] == 128 and r["whole"]}
    both = {10, 20} <= set(q)
    pair = {"q_10_over_20": q[10] / q[20], "holds": abs(q[10] / q[20] - 1) <= 0.15} if both else None
    Path(sys.argv[1]).write_text(json.dumps({"runs": runs, "pair": pair}, indent=1) + "\n")
    print("run              end   alpha /steady     Q  Q halves    gravity  Ec/U  stored   floor     gap   moved  repeated  failed")
    for r in runs:
        name = f"{r['tau']}-{r['cells'][0]}-{r['cells'][2]}-{r['seed']}"
        w = r["whole"]
        if not w:
            print(f"{name:14}{r['end']:6.0f}  not finished")
            continue
        halves = " ".join(f"{half['q']:.2f}" for half in r["halves"])
        failed = [key for key, good in r["checks"].items() if not good]
        print(
            f"{name:14}{r['end']:6.0f} {w['alpha']:7.4f} {w['alpha_over_steady']:7.3f} {w['q']:5.2f}  {halves}"
            f" {w['gravity_share']:9.2f} {w['kinetic_over_heat']:5.2f} {w['stored']:+7.3f} {w['floor']:+7.3f} {w['gap']:+7.3f}"
            f" {w['moved']:7.4f} {r['repeated']:9.2%}  {' '.join(failed) or '-'}"
        )
    if pair:
        print(f"Q at 10 over Q at 20: {pair['q_10_over_20']:.3f} {'holds' if pair['holds'] else 'FAILS'}")


if __name__ == "__main__":
    main()
