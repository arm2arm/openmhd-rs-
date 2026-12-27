#!/usr/bin/env python3
"""Plot the same four observables for each feedback pair, without time smoothing."""
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullLocator

from report import checked, first_kick


def draw(runs, target):
    ink, muted = "#172b40", "#455e73"
    styles = [("Thermal only", "#006998", (0, (4, 1.8))), ("Kinetic model", "#be431d", "-")]
    plt.rcParams.update({"font.size": 12, "text.color": ink, "axes.labelcolor": muted,
                         "axes.edgecolor": "#c7d4df", "xtick.color": muted, "ytick.color": muted})
    fig, grid = plt.subplots(4, 2, figsize=(13.1, 10.8), dpi=150, sharex=True, sharey="row")
    fig.subplots_adjust(left=.126, bottom=.105, right=.965, top=.833, wspace=.096, hspace=.20)
    fig.text(.035, .943, "How much gas moves away from the disc?", fontsize=23, weight="bold")
    fig.text(.036, .905, "Same galaxy mass and feedback prescriptions   /   Samples every 5 Myr   /   Gas layers centred at ±1 kpc",
             fontsize=12.4, color=muted)
    fig.legend(handles=[Line2D([], [], lw=2.7, color=c, ls=l, label=k) for k, c, l in styles],
               loc="upper right", bbox_to_anchor=(.976, .982), frameon=False, handlelength=2.8)
    for col, title in enumerate(["Original sample", "Five times as many particles"]):
        grid[0, col].set_title(title, fontsize=15, loc="left", pad=15, color=ink, weight="bold")
    labels = [("out", "Outward"), ("in", "Inward"), ("sfr", "Star formation"), ("a2_inner", "Aligned $A_2$")]
    for row, (key, name) in enumerate(labels):
        peak = max(r[key] for run in runs for r in run)
        left = grid[row, 0]
        if key == "out":
            left.set_yscale("asinh", linear_width=.01)
            # Even spacing by decades at large rates, with a linear portion near zero.
            ticks = [a for a in (0, .01, .1, 1, 10, 100, 1000) if a <= peak * 1.2]
            left.yaxis.set_major_locator(FixedLocator(ticks))
            left.yaxis.set_minor_locator(NullLocator())
            left.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:g}"))
            top = peak*1.7
        else:
            top = 1.10*peak
            left.yaxis.set_major_locator(MaxNLocator(4, steps=[1, 2, 2.5, 5, 10]))
        left.set_ylim(0, top)
        for col, ax in enumerate(grid[row]):
            ax.set_xlim(0, 500)
            ax.spines[["top", "right"]].set_visible(False)
            ax.spines["bottom"].set_zorder(0)
            ax.grid(axis="y", color="#dce5ec", linewidth=.8)
            ax.tick_params(length=0, pad=5, labelsize=10.5)
            if col == 0:
                unit = "\n" + r"($M_\odot$ yr$^{-1}$)" if key != "a2_inner" else ""
                ax.set_ylabel(name + unit, fontsize=11, weight="bold")
            if key == "out":
                tick = 5 * first_kick(runs[2*col+1])
                ax.axvspan(tick-5, tick, color="#e2a123", alpha=.34, linewidth=0, zorder=-1)
            if key == "a2_inner":
                ax.axhline(.2, color="#70879a", lw=1.2, ls=":", zorder=0)
                ax.set_xlabel("Time (Myr)", fontsize=11.5)
            for run, (_, colour, style) in zip(runs[2*col:2*col+2], styles):
                ax.plot([1000*r["gyr"] for r in run], [r[key] for r in run],
                        color=colour, lw=1.95, linestyle=style)
    fig.align_ylabels(grid[:, 0])
    fig.text(.036, .025, "Gold marks the first 5 Myr interval with kicks. The outward scale expands near zero. The dotted line marks the bar threshold.",
             fontsize=11.5, color=muted)
    fig.savefig(target)
    plt.close(fig)


if __name__ == "__main__":
    draw(checked(), Path(sys.argv[1]))
