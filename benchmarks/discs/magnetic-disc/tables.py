#!/usr/bin/env python3
"""Tabulate the registered MRI windows from complete, uninterrupted histories."""
from pathlib import Path
import statistics
import sys

from check import require, stats
from diagnostics import histories

ROOT = Path(__file__).resolve().parent
VERSIONS = ("v4", "v5", "v6", "v7")
KEYS = ("m12s11", "m12s29", "m16s11", "m16s29")


def measured(folder):
    data = dict(histories(folder, True))
    for rows in data.values():
        require([r["time"] for r in rows] == [i / 4 for i in range(241)], "incomplete trajectory")
    return data


def ratios(data):
    halves = [[stats(data[k][start:start+80]) for k in KEYS] for start in (81, 161)]
    result = [[b[i] / a[i] for a, b in zip(*halves)] for i in (0, 1)]
    means = [stats(data[k][81:]) for k in KEYS]
    result.append([statistics.fmean(s[i] for s in means[2:]) /
                   statistics.fmean(s[i] for s in means[:2]) for i in (0, 4)])
    return result


def comparison():
    print("| Method | Fine / coarse E | Fine / coarse stress ratio | Late / early E | "
          "Late / early Maxwell | Peak energy residual |")
    print("| --- | ---: | ---: | ---: | ---: | ---: |")
    for version in VERSIONS:
        data = measured(ROOT / "rows" / version)
        energy, maxwell, grid = ratios(data)
        residual = max(abs(r["total"]) for rows in data.values() for r in rows)
        print(f"| {version} | {grid[0]:.4f} | {grid[1]:.4f} | {min(energy):.3f}–{max(energy):.3f} | "
              f"{min(maxwell):.3f}–{max(maxwell):.3f} | {residual:.4g} |")


def paper():
    print(r"\newcommand{\mriTransportRows}{%")
    for version in VERSIONS:
        data = measured(ROOT / "rows" / version)
        if version != VERSIONS[0]:
            print(r"    \midrule")
        for key in KEYS:
            rows = data[key]
            e, m, _, fy, ratio = stats(rows[81:])
            peak = max(abs(r["total"]) for r in rows)
            residual = f"{1e9*peak:.3f}" if peak > 1e-10 else f"{1e9*peak:.4f}"
            if peak >= 1e-9:
                residual = r"\textbf{" + residual + "}"
            print(f"    {version} & {key[1:3]} & {key[-2:]} & {e:.5f} & {m:.5f} & {ratio:.5f} & "
                  rf"{100*fy:.1f}\% & {residual} \\")
    print("}")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        comparison()
    elif sys.argv[1:] == ["paper"]:
        paper()
    else:
        sys.exit("use tables.py [paper]")
