"""Show where the measured discrepancy enters the accepted gas increments."""
import argparse
import csv
from itertools import accumulate
from pathlib import Path
from statistics import mean

from measure import SEEDS, pick
from plot import BLUE, GREY, GRID, INK, TEAL, VIOLET, Patch, plt

COLORS = (BLUE, VIOLET, TEAL)
METHODS = ("area", "margin")
MARKS = (("native", 0., BLUE), ("area", .81, VIOLET), ("area-split", 1.19, TEAL),
         ("margin", 1.81, VIOLET), ("margin-split", 2.19, TEAL))


def guide(ax, title):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID)
    ax.tick_params(length=0, pad=5, which="both")
    ax.set_title(title, loc="left", size=13, weight="bold", pad=12)
    ax.set_yscale("log")


def plot(folder):
    with (folder/"windows.csv").open() as stream:
        wide = pick(list(csv.DictReader(stream)), window="wide", side="boundary", zone="all")
    with (folder/"steps.csv").open() as stream:
        steps = pick(list(csv.DictReader(stream)), side="cells", term="exact")
    fig, grid = plt.subplots(2, 2, figsize=(12.2, 10.1), sharey="row")
    fig.subplots_adjust(left=.095, right=.965, top=.785, bottom=.145, wspace=.16, hspace=.45)
    fig.text(.05, .943, "Mass transfer through two shock spacings", size=21, weight="bold")
    fig.text(.05, .902, "Quiet moving mesh   •   128 central labels   •   Three tiles per treatment",
             size=12, color=GREY)
    names = ("Native", "Unchanged tracking", "Live split")
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(COLORS, names)],
               loc="upper left", ncol=3, bbox_to_anchor=(.04, .884), frameon=False)
    for ax, term, head in zip(grid[0], ("instant", "accepted"),
                              ("Boundary faces   /   Endpoint discrepancy",
                               "Boundary faces   /   Integrated error")):
        guide(ax, head)
        ax.set_xticks([0., 1., 2.], ["Native", "Area", "Margin"])
        ax.set_xlim(-.36, 2.48)
        ax.margins(y=.18)
        for method, x, color in MARKS:
            values = [float(q["absolute"]) for q in pick(wide, method=method, term=term)]
            ax.plot([x, x], [min(values), max(values)], marker="_", color=INK, lw=1.5)
            ax.plot(x, mean(values), marker="o", ms=8, color=color)
            ax.annotate(f"{mean(values):.3g}", (x, max(values)), xytext=(0, 8),
                        textcoords="offset points", ha="center", color=color, size=10)

    for ax, method in zip(grid[1], METHODS):
        guide(ax, "Cell updates   /   "+method.title()+" and native gas")
        ax.axvspan(.30, .65, facecolor=GRID, alpha=.55)
        for name, color in zip(("native", method, method+"-split"), COLORS):
            for seed in SEEDS:
                series = pick(steps, method=name, seed=str(seed))
                x = [float(q["stop"]) for q in series]
                y = list(accumulate(float(q["absolute"]) for q in series))
                ax.step(x, y, where="post", color=color, lw=1.8, alpha=.73)
                ax.plot(x[-1], y[-1], color=color, ms=4, marker="o", alpha=.85)
        ax.set_xlim(0., 2.12)
        ax.set_xticks([0., .3, .65, 1., 1.5, 2.])
        ax.set_xlabel("Shock travel in initial spacings", color=GREY, labelpad=7)
    grid[0, 0].set_ylabel("Absolute mass sum", color=GREY, labelpad=9)
    grid[1, 0].set_ylabel("Cumulative absolute error", color=GREY, labelpad=9)
    fig.text(.05, .063, "Top panels show means and ranges for steps starting in the shaded interval, 0.30–0.65 spacings.",
             color=GREY, size=10.4)
    fig.text(.05, .035, "Below, each line sums errors against exact cell changes for one tile. All masses use units of 128 h³ at unit density.",
             color=GREY, size=10.4)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    root = parser.parse_args().directory
    plot(root).savefig(root/"transfer.png", dpi=165)
