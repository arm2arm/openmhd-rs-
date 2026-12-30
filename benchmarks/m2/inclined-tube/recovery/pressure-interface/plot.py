"""Plot the from-seed trajectories and the common visible Figure 15 readings."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
BAND = "#d5e0e8"
RULES = dict(drift=("#a0741d", "-."), local=("#1a5695", "-"),
             pressure=("#047665", "--"), interface=("#bb4227", "-"))
TIMES = [0, 16, 32, 48, 64]
LABELS = ["0", "1/64", "1/32", "3/64", "1/16"]


def axes(ax, title):
    ax.set_title(title, fontsize=11.4, weight="bold", loc="left", pad=10)
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=5)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
    ax.set_xlim(0, 64)
    ax.set_xticks(TIMES, LABELS)


def drawing(ax, points, factor):
    ticks, rows = zip(*points)
    center, lower, upper = [[factor*x for x in col] for col in zip(*rows)]
    ax.fill_between(ticks, lower, upper, color=BAND, zorder=-2, lw=0)
    ax.plot(ticks, center, color=INK, ls=":", lw=2.3, zorder=5)


def legend(fig, y):
    handles = [Line2D([], [], lw=2.4, color=color, ls=style, label=rule.title())
               for rule, (color, style) in RULES.items()]
    handles += [Line2D([], [], color=INK, lw=2.4, ls=":", label="Figure 15"),
                Patch(color=BAND, label="Stroke range")]
    fig.legend(handles=handles, loc="center", frameon=False, ncol=6,
               bbox_to_anchor=(.5, y), columnspacing=1.6, fontsize=10)


def table(report, samples, output):
    """Export a long-form table on common clocks, leaving clipped readings empty."""
    with output.open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["tick", "time", "N", "method", "energy", "axial", "energy_center",
                         "energy_low", "energy_high", "axial_center", "axial_low", "axial_high"])
        for i, sample in enumerate(samples):
            for j, n in enumerate((16, 32)):
                power = sample["energy"]["paper"][j]
                axis = sample["axial"]["paper"][j] if i >= 32 else [None]*3
                for rule in RULES:
                    track = report["grids"][str(n)]["track"][rule]["curve"]
                    writer.writerow([i, i/1024, n, rule, *track[i*n//16], *power, *axis])


def plot(report, samples, folder):
    table(report, samples, folder/"matched.csv")
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, grid = plt.subplots(2, 2, sharey="row", figsize=(12, 9.1))
    fig.subplots_adjust(left=.077, right=.965, bottom=.125, top=.765, wspace=.125, hspace=.494)
    fig.text(.05, .936, "Coupled magnetic transport on fixed meshes", weight="bold", fontsize=18)
    fig.text(.05, .889, "All four rules evolve the same initial gas and field on each grid. Time is in box crossings.",
             fontsize=10.6, color=TEXT)
    legend(fig, .838)
    for j, n in enumerate((16, 32)):
        data = report["grids"][str(n)]["track"]
        for col, (metric, label, factor) in enumerate((
                ("energy", "Retained magnetic energy (%)", 100),
                ("axial", "Axial ratio (×10⁻³)", 1000))):
            ax = grid[col, j]
            axes(ax, f"N = {n}     {label}")
            ax.tick_params(labelleft=True)
            points = [(i, s[metric]["paper"][j]) for i, s in enumerate(samples) if
                      metric == "energy" or i >= 32]
            drawing(ax, points, factor)
            for name, (color, style) in RULES.items():
                values = [factor*row[col] for row in data[name]["curve"]]
                ax.plot([t*16/n for t in range(len(values))], values,
                        color=color, ls=style, lw=2.2 if name == "interface" else 1.8)
            if col:
                ax.set_ylim(bottom=0)
    fig.text(.05, .042, "The axial reference starts at the first mutually visible sample. The band measures reading precision in the drawing.",
             fontsize=9.6, color=TEXT)
    fig.savefig(folder/"curves.png", dpi=165)
    fig, pair = plt.subplots(1, 2, figsize=(12, 5.2))
    fig.subplots_adjust(left=.085, right=.965, bottom=.21, top=.68, wspace=.25)
    fig.text(.05, .89, "Change in the measured ratios from N = 16 to N = 32",
             weight="bold", fontsize=17)
    legend(fig, .802)
    for metric, ax, title, scale in (("energy", pair[0], "Retained energy (percentage points)", 100),
                                     ("axial", pair[1], "Axial ratio (×10⁻³)", 1000)):
        axes(ax, title)
        ax.axhline(0, color=TEXT, lw=1.1)
        points = []
        for i in range(0 if metric == "energy" else 32, 65):
            a, b = samples[i][metric]["paper"]
            points.append((i, (b[0]-a[0], b[1]-a[2], b[2]-a[1])))
        drawing(ax, points, scale)
        for name, (color, style) in RULES.items():
            ax.plot([x*scale for x in report["separation"][name][metric]["delta"]],
                    color=color, ls=style, lw=2.2 if name == "interface" else 1.8)
    fig.text(.05, .055, "Positive values mean the fine-grid ratio is larger. The band uses opposite edges of the two published strokes.",
             fontsize=9.6, color=TEXT)
    fig.savefig(folder/"ordering.png", dpi=165)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    plot(json.loads((HERE/"report.json").read_bytes()),
         json.loads((HERE.parent/"phase/report.json").read_bytes())["samples"], args.folder)
