"""Plot the measured history and predictor effects from report.json."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
BLUE, RED, TEAL, GOLD = "#14518e", "#ae422a", "#047565", "#ba7618"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
NAMES = ("drift", "local", "jump")


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, panels = plt.subplots(1, 2, figsize=(11.8, 5.85))
    fig.subplots_adjust(left=.085, right=.965, bottom=.31, top=.73, wspace=.23)
    fig.text(.044, .925, "Switching magnetic states and predictors", fontsize=18, weight="bold")
    fig.text(.044, .856, "Forward probe at t = 1/16. Both panels show N = 32 minus N = 16 in axial ratio per crossing, multiplied by 1000.",
             fontsize=10.6, color=TEXT)
    for ax in panels:
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.axhline(0, color=TEXT, lw=.9)
        ax.set_xlim(-.48, 2.48)
        ax.set_xticks(range(3), ["Drift", "Local", "Jump"])
        ax.margins(y=.16)
    a, b = panels
    a.set_title("Rate difference for each face rule", fontsize=12, weight="bold", loc="left", pad=12)
    b.set_title("Change from Local to Drift", fontsize=12, weight="bold", loc="left", pad=12)
    rates = report["fine_minus_coarse_rates"]["endpoint"]
    effects = report["endpoint_effects"]
    for i, name in enumerate(NAMES):
        for state, color, shift in (("l", RED, -.036), ("d", BLUE, .036)):
            y = [1000*rates[state+p][name]["axial"]["net"] for p in "ld"]
            x = [i+shift+offset for offset in (-.17, .17)]
            a.plot(x, y, color=color, lw=2.2)
            for x0, y0, marker in zip(x, y, ("o", "D")):
                a.scatter(x0, y0, marker=marker, s=51, color=color, edgecolor="white", lw=.9, zorder=5)
                if i == 0 and state == "d":
                    a.annotate(f"{y0:+.3f}", (x0, y0), xytext=(-4 if marker == "o" else 4, 9), textcoords="offset points",
                               ha="center", color=color, fontsize=9, weight="bold")
        change = effects[name]["axial"]["net"]
        for key, offset, color in (("incoming", -.17, TEAL), ("predictor", .17, GOLD)):
            value = 1000*change[key]
            b.bar(i+offset, value, width=.30, color=color, zorder=3)
            b.annotate(f"{value:+.3f}", (i+offset, value),
                       xytext=(0, 6 if value > 0 else -13), textcoords="offset points",
                       ha="center", color=color if value > 0 else "#914f00",
                       fontsize=9, weight="bold")
        b.scatter(i, 1000*change["total"], color=INK, s=52, marker="D", linewidth=.8,
                  edgecolor="white", zorder=5)
    keys = [Line2D([], [], color=RED, lw=2.2, label="Local state"),
            Line2D([], [], color=BLUE, lw=2.2, label="Drift state"),
            Line2D([], [], color=TEXT, marker="o", ls="", label="Local predictor"),
            Line2D([], [], color=TEXT, marker="D", ls="", label="Drift predictor")]
    a.legend(handles=[keys[k] for k in (0, 2, 1, 3)], frameon=False, loc="upper center", ncol=2,
             bbox_to_anchor=(.5, -.14), fontsize=9.6)
    b.legend(handles=[Patch(color=TEAL, label="Incoming state"),
                      Patch(color=GOLD, label="Predictor"),
                      Line2D([], [], color=INK, marker="D", ls="", label="Total")],
             frameon=False, loc="upper center", ncol=3, bbox_to_anchor=(.5, -.14), fontsize=9.6)
    fig.text(.044, .049, "The bars average both orders of switching the incoming field and the predictor. Their sum gives the total change.",
             color=TEXT, fontsize=9.8)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    plot(json.loads((HERE / "report.json").read_bytes()), cli.parse_args().output)
