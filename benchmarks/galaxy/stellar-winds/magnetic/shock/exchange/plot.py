"""Plot the measured central mass error and the fixed-state boundary comparison."""
import argparse
from itertools import accumulate
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from mass import METHODS, MODES, SEEDS, verify

INK = "#14334a"
GREY = "#425c70"
BLUE = "#225989"
RUST = "#ac481c"
TEAL = "#00756f"
SHADE = "#f4e9d8"
TITLES = {"flow": "Original offsets   ±0.20 h", "quiet": "Reduced offsets   ±0.02 h"}
NAMES = ["HLLC", "Exact", "HLLC", "Exact", "Exact"]
STATES = ["Face", "Face", "Centre", "Centre", "Planar"]
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": GREY, "ytick.color": GREY})


def style(ax):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#dce6ee")
    ax.tick_params(length=0, pad=5)
    ax.axhline(0, color=GREY, lw=.9)


def plot(data):
    fig, axes = plt.subplots(2, 2, figsize=(11.6, 9.5), sharey="row")
    fig.subplots_adjust(left=.105, right=.965, top=.79, bottom=.16, wspace=.10, hspace=.51)
    fig.text(.055, .943, "Mass transfer across the two central columns", size=21, weight="bold")
    fig.text(.055, .891, "128 original cells per run   •   errors per nominal cell volume   •   each line follows one tile",
             size=12, color=GREY)
    handles = [Line2D([], [], color=BLUE, lw=2, label="Accumulated mass error"),
               Line2D([], [], color=TEAL, lw=2, ls="--", label="Time integration contribution"),
               Patch(facecolor=SHADE, label="Window for step starts")]
    fig.legend(handles=handles, loc="upper left", ncol=3, bbox_to_anchor=(.045, .871), frameon=False)
    for j, mode in enumerate(MODES):
        ax = axes[0, j]
        style(ax)
        ax.set_title(TITLES[mode], loc="left", size=13.5, weight="bold", pad=10)
        ax.axvspan(.30, .65, facecolor=SHADE, zorder=-1)
        for seed in SEEDS:
            points = [q for q in data["steps"] if q["seed"] == seed and q["mode"] == mode and q["start"] < 1.]
            for key, color, line in (("error", BLUE, "-"), ("integration", TEAL, "--")):
                ax.plot([0.] + [q["stop"] for q in points],
                        [0.] + list(accumulate(q[key] for q in points)), color=color,
                        ls=line, alpha=.86, lw=2.)
        ax.set_xlabel("Shock travel in initial spacings", color=GREY)
        ax.set(xticks=[0., .2, .4, .6, .8, 1.], xlim=(-.035, 1.12))
        if j == 0:
            ax.set_ylabel("Accumulated error", color=GREY)
        ax = axes[1, j]
        style(ax)
        windows = [q for q in data["windows"] if q["mode"] == mode and q["window"] == "primary"]
        for i, method in enumerate(METHODS):
            for dx, suffix, color in ((-.18, "", BLUE), (.18, "_abs", RUST)):
                vals = [q[method + suffix] for q in windows]
                x = i + dx
                ax.bar(x, mean(vals), width=.34, color=color)
                ax.plot([x, x], [min(vals), max(vals)], color=INK, marker="_", lw=1.6)
        ax.set_xticks(range(len(METHODS)), [a + "\n" + b for a, b in zip(NAMES, STATES)])
        if j == 0:
            ax.set_ylabel("Error in transferred mass", color=GREY)
    fig.legend(handles=[Patch(facecolor=BLUE, label="Signed face error"),
                        Patch(facecolor=RUST, label="Sum of absolute face errors"),
                        Line2D([], [], color=INK, marker="|", label="Tile range")],
               loc="upper left", ncol=3, bbox_to_anchor=(.045, .47), frameon=False)
    fig.text(.055, .065, "Bars compare fixed states in the shaded window. Exact denotes an ideal-gas Riemann solve.", color=GREY)
    fig.text(.055, .035, "Face uses reconstructed values. Centre omits spatial slopes. Planar supplies exact cell averages.", color=GREY)
    return fig


def split_plot(data):
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 5.65), sharey=True)
    fig.subplots_adjust(left=.11, right=.965, top=.68, bottom=.22, wspace=.105)
    fig.text(.055, .918, "The central cells lose mass while the reference gains it", size=20, weight="bold")
    fig.text(.055, .844, "Primary window split at each measured mass-error minimum   •   descriptive comparison across three tiles",
             size=11.6, color=GREY)
    handles = [Patch(facecolor=TEAL, label="Exact moving-cell change"),
               Patch(facecolor=BLUE, label="Measured change"),
               Line2D([], [], color=INK, marker="|", label="Tile range")]
    fig.legend(handles=handles, loc="upper left", ncol=3, bbox_to_anchor=(.045, .811), frameon=False)
    for j, mode in enumerate(MODES):
        ax = axes[j]
        style(ax)
        ax.set_title(TITLES[mode], loc="left", size=13.5, weight="bold", pad=10)
        for i, stage in enumerate(("fall", "rise")):
            rows = [q for q in data["turn"] if q["mode"] == mode and q["window"] == stage]
            for shift, key, color in ((-.18, "reference", TEAL), (.18, "measured", BLUE)):
                values = [q[key] for q in rows]
                x = i+shift
                y = mean(values)
                ax.bar(x, y, width=.33, color=color)
                ax.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.6)
                ax.text(x, (max(values)+.008) if y>0 else (min(values)-.008), f"{y:+.3f}",
                        va="bottom" if y>0 else "top", ha="center", size=10.4)
        ax.set(ylim=(-.23, .14), xticks=[0., 1.], yticks=[-.20, -.15, -.10, -.05, 0., .05, .10])
        ax.set_xticklabels(["To minimum", "After minimum"])
        if j == 0:
            ax.set_ylabel("Mass change per nominal cell volume", color=GREY)
    fig.text(.055, .09, "Positive values mean the central 128 cells gain mass. Each bar is a mean over the original label set.", color=GREY)
    fig.text(.055, .043, "The cumulative error reaches its minimum after the shock travels 0.530–0.541 initial spacings.", color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    folder = parser.parse_args().destination
    folder.mkdir(exist_ok=True, parents=True)
    values = verify()
    plot(values).savefig(folder / "exchange.png", dpi=165)
    split_plot(values).savefig(folder / "turn.png", dpi=165)
