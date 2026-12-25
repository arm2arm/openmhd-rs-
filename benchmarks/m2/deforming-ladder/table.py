#!/usr/bin/env python3
"""Rebuild the C3 tables from the magnetic errors of ../paired-divergence/rows/evolved.txt.

usage: table.py errors | families
"""

import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROWS = HERE.parent / "paired-divergence" / "rows" / "evolved.txt"
SIZES = (8, 16, 32, 64)


def errors():
    """Magnetic error by family and cells per side."""
    out = {}
    for line in ROWS.read_text(encoding="utf-8").splitlines():
        word = line.split()
        if word[0] == "FIELD":
            wave, n, sites, motion = word[1].split("-")[:4]
            sites = "displaced" if sites == "jitter" else sites
            out.setdefault((wave, sites, motion), {})[int(n)] = float(word[3])
    return out


def states():
    """Budget error or progress of each 64³ case."""
    lines = (HERE / "ladder.tsv").read_text(encoding="utf-8").splitlines()
    rows = [line.split("\t") for line in lines if not line.startswith("#")][1:]
    return {tuple(row[:3]): row[3] for row in rows}


def fitted(error):
    """Least-squares order on 16³ to 64³."""
    x = [-math.log(n) for n in SIZES[1:]]
    y = [math.log(error[n]) for n in SIZES[1:]]
    a, b = sum(x) / 3, sum(y) / 3
    return sum((u - a) * (v - b) for u, v in zip(x, y)) / sum((u - a) ** 2 for u in x)


def main(table):
    found, state = errors(), states()
    if table == "errors":
        for family in state:
            error = found[family]
            cells = [f"{100 * error[n]:.2f}%" if n in error else state[family] for n in SIZES]
            for a, b in zip(SIZES, SIZES[1:]):
                both = a in error and b in error
                cells.append(f"{math.log2(error[a] / error[b]):.2f}" if both else "–")
            print("| " + " | ".join([*family, *cells]) + " |")
    else:
        for family in sorted(state, key=lambda f: f[1] != "regular"):
            error = found[family]
            if 64 in error:
                budget = state[family].replace("-", "−")
                print("| " + " | ".join([*family, f"{100 * error[64]:.3f}%",
                                         f"{fitted(error):.2f}", budget]) + " |")


if __name__ == "__main__":
    main(sys.argv[1])
