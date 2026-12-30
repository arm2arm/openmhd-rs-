"""Show the accepted axial ordering and paired accuracy tradeoffs."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
BLUE, RED, TEAL, GOLD = "#14518e", "#ae422a", "#047565", "#af681a"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"


def paired_bars(ax, data, groups, names, colours):
    for i, (values, name, colour) in enumerate(zip(data, names, colours)):
        xs = [j+.346*(i-.5) for j in range(len(values))]
        ax.bar(xs, values, width=.31, color=colour, label=name)
    ax.set_xticks(range(len(groups)), groups)


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, grid = plt.subplots(2, 2, figsize=(11.8, 8.6))
    fig.subplots_adjust(left=.085, right=.965, bottom=.173, top=.827, wspace=.23, hspace=.79)
    fig.text(.046, .94, "Keeping Local jumps only on the tube rim", weight="bold", fontsize=18)
    fig.text(.046, .891, "One tick spans 1/1024 of a crossing. Each interval contains one coarse step and two fine steps.",
             fontsize=10.6, color=TEXT)
    titles = ["Axial separation, N = 32 minus N = 16", "Change in axial separation over one interval",
              "Change in energy loss relative to Local", "Change in translation error relative to Local"]
    for ax, title in zip(grid.flat, titles):
        ax.set_title(title, fontsize=11.2, weight="bold", loc="left", pad=10)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.axhline(0, color=TEXT, lw=.9)
        ax.margins(y=.13)
    (a, b), (c, d) = grid
    a.set_xticks([11, 12, 13])
    a.set_xlim(10.85, 13.15)
    for code, label, colour, marker in (("drift", "Drift", RED, "^"),
                                        ("local", "Local", BLUE, "o"),
                                        ("rim", "Local on rim", TEAL, "D")):
        values = [report["series"][str(j)][code]["axial"]*1e6 for j in (11, 12, 13)]
        a.plot([11, 12, 13], values, label=label, color=colour, marker=marker, lw=2,
               markeredgecolor="white", markeredgewidth=.7, ms=7)
    values = [[1e6*w["changes"][name]["axial"][term] for w in report["windows"]]
              for name, term in (("conditional", "net"), ("rim", "native_net"))]
    paired_bars(b, values, ["11–12", "12–13"], ("Reset at each step", "Carried state"), (GOLD, TEAL))
    for ax, code, sign in ((c, "energy", -1), (d, "translation", 1)):
        values = []
        for g in report["grids"]:
            states = [g["snapshots"][str(j*g["n"]//16)] for j in (12, 13)]
            values.append([sign*1e6*(s["rim"][code]-s["local"][code]) for s in states])
        paired_bars(ax, values, ["Tick 12", "Tick 13"], ("N = 16", "N = 32"), (BLUE, TEAL))
    for ax in grid.flat:
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.155), ncol=3, frameon=False, fontsize=9)
    fig.text(.046, .047, "All scales are in millionths of their normalized ratios. Negative bars in the lower panels mean a smaller loss or error.",
             color=TEXT, fontsize=9.6)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    plot(json.loads((HERE / "report.json").read_bytes()), cli.parse_args().output)
