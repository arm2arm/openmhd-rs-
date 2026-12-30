"""Plot measured paired trajectories and fixed-grid readings from Figure 15."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from reduce import HERE, require, sha


def plot(results, path):
    raw = (HERE.parent/"figure-15/figure-15.csv").read_bytes()
    require(sha(raw) == "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c",
            "different Figure 15 paths")
    data = list(csv.DictReader(raw.decode().splitlines()))
    ink, muted, faint = "#172f44", "#4b6071", "#dce6ec"
    blue, red, green = "#2758a5", "#c84c16", "#007c69"
    series = [("corrected", "Correction on", blue, "o"),
              ("shadow", "Correction off", red, "s"),
              ("figure15", "Published fixed grid", green, "D")]
    plt.rcParams.update({"text.color": ink, "axes.labelcolor": muted, "xtick.color": muted,
                         "ytick.color": muted, "font.size": 10.5})
    fig = plt.figure(figsize=(12.5, 8.6))
    grid = fig.add_gridspec(2, 2, left=.085, right=.962, bottom=.155, top=.757,
                            wspace=.224, hspace=.65, height_ratios=(1.87, 1))
    fig.text(.045, .931, "The inclined tube with and without induction correction",
             fontsize=19, weight="bold")
    fig.text(.045, .885, "One gas trajectory supplies both calculations with the same face fluxes.",
             fontsize=12, color=muted)
    fig.legend(handles=[Line2D([], [], lw=2.2, marker=m, ms=5, color=c, label=name,
                               ls="--" if k == "figure15" else "-") for k, name, c, m in series],
               loc="center left", bbox_to_anchor=(.036, .837), ncol=3, frameon=False, fontsize=11)
    samples = results["full-16"]["stages"]["samples"]
    for j, (metric, panel, units, factor) in enumerate((
            ("energy", "B2", "Magnetic energy retained (%)", 100.),
            ("axial", "Bz", "Mean axial ratio (×10⁻³)", 1000.))):
        top = fig.add_subplot(grid[0, j])
        bottom = fig.add_subplot(grid[1, j])
        for ax in (top, bottom):
            ax.set_axisbelow(True)
            ax.grid(color=faint, lw=.9)
            ax.tick_params(length=0, pad=6)
            for s in ax.spines.values():
                s.set_visible(False)
        top.set_title(f"N = 16    /    {units}", fontsize=12, loc="left", weight="bold", pad=11)
        top.set_xlabel("Time in box crossings", labelpad=7)
        top.set_xticks([0., .25, .5, .75, 1.])
        top.set_xlim(-.01, 1.15)
        for k, _, color, marker in series:
            if k == "figure15":
                pts = [(float(r["t"]), float(r["ratio"])*factor) for r in data if
                       r["panel"] == panel and r["N"] == "16" and r["mesh"] == "fixed"]
                top.plot(*zip(*pts), color=color, ls="--", lw=2.1, zorder=3)
                top.plot(*pts[-1], color=color, marker=marker, ms=5)
                if j == 0:
                    top.annotate("Plot boundary", pts[-1], xytext=(10, -5),
                                 textcoords="offset points", color=color, fontsize=9.5)
            else:
                col = (1 if k == "corrected" else 5) + j
                pts = [(0., 0. if j else 100.)]+[(r[0]/1024, r[col]*factor) for r in samples]
                top.plot(*zip(*pts), color=color, lw=2.1, zorder=4)
                for x, y in pts:
                    if x in (1/16, .25, .5, .75, 1.):
                        top.plot(x, y, marker=marker, color=color, ms=5, zorder=5)
            if pts[-1][0] >= .999:
                last = pts[-1][1]
                top.text(1.025, last, f"{last:.3f}" if j else f"{last:.2f}",
                         va="center", color=color, weight="bold", fontsize=9.8)
        if j == 0:
            top.set_ylim(min(50., min(r[5]*100 for r in samples)-4), 103.)
        else:
            top.set_ylim(bottom=-.20)
        bottom.set_title(f"t = 1/16    /    {units}", fontsize=12, loc="left", weight="bold", pad=10)
        bottom.set_yticks([0, 1], labels=["N = 32", "N = 16"])
        bottom.set_ylim(-.45, 1.65)
        if j == 0:
            bottom.set_xlim(91.9, 100.9)
            bottom.set_xticks([92., 94., 96., 98., 100.])
        else:
            bottom.set_xlim(-.04, 1.24)
            bottom.set_xticks([0., .3, .6, .9, 1.2])
        for n, offset in ((16, 1), (32, 0)):
            case = results[f"short-{n}"]["frames"][-1]
            for k, _, color, marker in series:
                v = case[k][metric]
                x = (v["estimate"] if k == "figure15" else v)*factor
                bottom.plot(x, offset, marker=marker, color=color, ms=7)
                label = f"{x:.3f}" if j else f"{x:.2f}"
                bottom.text(x, offset+.20, label, ha="center", color=color, fontsize=9.7)
    fig.text(.045, .069, "The axial ratio is the mean absolute field along the tube divided by the initial RMS field. "
             "Published paths end at the visible boundary.", fontsize=9.6, color=muted)
    fig.text(.045, .032, "Fixed curves adapted from Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, "
             "Figure 15 (CC BY 4.0).  OpenMHD-RS measurements use the discrete initial field.",
             fontsize=9.5, color=muted)
    fig.savefig(path, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(json.loads((HERE/"report.json").read_bytes()), args.output)
