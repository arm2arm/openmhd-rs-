"""Capacity scenario from a measured fixed-metric MHD run, without an evolution."""
import argparse
import gzip
import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np


SOURCE = Path(__file__).resolve().parents[2] / "tests/reference/m2_c03_recovery/bdeda42e1f/newton-rigid64.json.gz"


def projection():
    record = json.loads(gzip.decompress(SOURCE.read_bytes()))
    case = record["case"]
    if not (record["diagnostic_passed"] and str(record["job"]) == "1672"
            and case["n"] == 64 and case["threads"] == 32
            and case["source"].startswith("bdeda42e1f")):
        raise ValueError("unrecognized memory reference")
    peak_kib = record["commands"][-1]["rss_kib"]
    return peak_kib / case["n"]**3


def plot(path, budget):
    rate = projection()
    n = 2 ** np.arange(6, 11)
    x = np.arange(len(n))
    gas = rate*n**3/2**20
    cap = budget*2**20/n**3
    for side, size, limit in zip(n, gas, cap):
        print(f"N={side:4d}   gas {size:9.2f} GiB   budget per gas cell + particle {limit:7.3f} KiB")
    ink, gray = "#142c44", "#4d6376"
    fig, axis = plt.subplots(figsize=(11, 5.2))
    fig.subplots_adjust(left=.10, right=.962, top=.75, bottom=.22)
    fig.text(.055,.907,"How much memory would a larger mesh need?", fontsize=20, color=ink, weight="bold")
    fig.text(.055,.837,f"Fixed-metric gas solver   /   {rate:.2f} KiB per cell at 64³   /   constant bytes per cell assumed above 64³",
             fontsize=11, color=gray)
    axis.set_yscale("log", base=2)
    axis.set_ylim(4, 140000)
    ticks = [8, 32, 128, 512, 2048, 8192, 32768]
    axis.set_yticks(ticks, ["8 GiB", "32 GiB", "128 GiB", "512 GiB", "2 TiB", "8 TiB", "32 TiB"])
    axis.set_xticks(x, [f"{side}³" for side in n])
    axis.set_xlim(-.35,4.35)
    axis.grid(axis="y", color="#dee5ec", lw=.8)
    axis.axhline(budget, color="#a04d16", lw=1.6)
    axis.text(-.31,budget*1.50, f"Two-node planning budget   {budget:g} GiB", color="#8c4216", fontsize=10)
    axis.plot(x,gas, ls="--", color="#087e82", lw=1.8)
    axis.scatter(x[1:],gas[1:], s=65,edgecolors="#087e82", facecolors="white",linewidth=2, zorder=3)
    axis.scatter(x[0],gas[0], s=78,color=ink, zorder=3)
    for i, size in enumerate(gas):
        label = f"{size:,.1f} GiB" if size < 1024 else f"{size/1024:.1f} TiB"
        if i==0:
            label = "Measured\n" + label
        axis.annotate(label,(i,size),xytext=((0,12) if i==0 else (-8,10)),
                      textcoords="offset points", ha="center" if i==0 else "right",
                      weight="bold",color=ink,fontsize=10)
    axis.tick_params(length=0, colors=gray, pad=6, labelsize=10)
    axis.spines[:].set_visible(False)
    fig.text(.055,.093,"Only the first point is measured. Larger points exclude dark matter, gravity grids, MPI halos and local-step registers.",
             color=gray, fontsize=10)
    fig.text(.055,.046,"Newton job 1672   ·   32 CPU cores   ·   64³ rigid vortex   ·   The budget reserves part of each node for overhead.",
             color=gray, fontsize=10)
    fig.savefig(path, dpi=155)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    cli.add_argument("--budget-gib", type=float, default=500.)
    args = cli.parse_args()
    if not np.isfinite(args.budget_gib) or args.budget_gib <= 0:
        cli.error("positive finite memory budget required")
    plot(args.output, args.budget_gib)
