#!/usr/bin/env python3
"""Compare the ten registered nonlinear ratios for each completed discretisation."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator

from tables import ROOT, measured, ratios


def plot(path):
    versions = [("v4", "Fourth difference", "#6a707b", "o"),
                ("v5", "Filtered residual", "#a74d25", "s"),
                ("v6", "Separate directions", "#7458a3", "^"),
                ("v7", "Tangential fit", "#006e75", "D")]
    cases = [ratios(measured(ROOT / "rows" / v)) for v, *_ in versions]
    ink = "#142f43"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "font.family": "DejaVu Sans",
                         "axes.labelcolor": ink, "axes.titlecolor": ink, "xtick.color": ink,
                         "ytick.color": ink, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.spines.bottom": False, "axes.spines.left": False, "xtick.major.size": 0,
                         "ytick.major.size": 0})
    fig, axes = plt.subplots(1, 3, figsize=(11.6, 3.75), gridspec_kw={"width_ratios": (1, 1, 1)})
    fig.subplots_adjust(left=.115, right=.985, bottom=.22, top=.74, wspace=.45)
    titles = ["Fluctuation energy", "Maxwell stress", "Grid comparison"]
    labels = ["12, seed 11", "12, seed 29", "16, seed 11", "16, seed 29"]
    for i, ax in enumerate(axes):
        rows = labels if i < 2 else ["Energy", "Stress / P"]
        ax.set_xscale("log", base=2)
        ax.axvspan(0.5, 2, color="#e2f1e9", zorder=0)
        ax.axvline(1, color="#48866b", linewidth=1, zorder=1)
        for wall in (.5, 2):
            ax.axvline(wall, color="#83ad9d", ls=":", lw=.9, zorder=1)
        for j, ((_, label, color, shape), case) in enumerate(zip(versions, cases)):
            ax.scatter(case[i], [r + (j-1.5)*len(rows)*.052 for r in range(len(rows))],
                       color=color, marker=shape, edgecolor="white", linewidth=.6, s=48, zorder=3,
                       label=label)
        low = min(min(c[i]) for c in cases)
        high = max(max(c[i]) for c in cases)
        ax.set(xlim=(min(.175, low*.78), max(3.2, high*1.24)),
               ylim=(len(rows)-.5, -.5), yticks=range(len(rows)),
               yticklabels=rows if i != 1 else [""]*len(rows),
               xlabel="Late / early" if i < 2 else "Fine / coarse")
        ax.xaxis.set_major_locator(FixedLocator([.25, .5, 1, 2, 4, 8]))
        ax.xaxis.set_major_formatter(lambda x, _: f"{x:g}")
        ax.set_title(titles[i], weight="bold", loc="left", pad=10)
        for r in range(len(rows)-1):
            ax.axhline(r+.5, lw=.6, color="#cbd6d9", zorder=1)
    axes[0].set_ylabel("Vertical cells, seed")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.04, .995), ncol=4, frameon=False,
               handletextpad=.3, columnspacing=1.3)
    fig.text(.784, .934, "Allowed range    0.5 to 2", color="#285f49", weight="bold")
    fig.text(.027, .035, "Early and late windows cover 20–40 and 40–60 in Ωt.   Grid ratios use both seeds.   "
             "Each point must fall inside the band.", fontsize=9.5)
    pdf = path.suffix == ".pdf"
    fig.savefig(path, dpi=175, metadata={"CreationDate": None} if pdf else {"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    plot(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "comparison.png")
