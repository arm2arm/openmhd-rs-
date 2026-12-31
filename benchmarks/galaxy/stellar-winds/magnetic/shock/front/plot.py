"""Visualize stratum errors, one-sided substitutions and the first upstream reversal."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from sides import CLASSES, MODES, pick, verify
from timing import timing

INK = "#14334a"
GREY = "#425c70"
BLUE = "#245c89"
RUST = "#b04e1f"
TEAL = "#00756f"
VIOLET = "#6d5498"
GRID = "#dce6ee"
TITLES = {"flow": "Original offsets   ±0.20 h", "quiet": "Reduced offsets   ±0.02 h"}
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": GREY, "ytick.color": GREY})


def style(ax, horizontal=False):
    ax.spines[:].set_visible(False)
    ax.set_axisbelow(True)
    ax.grid(axis="x" if horizontal else "y", color=GRID)
    ax.tick_params(length=0, pad=5)
    (ax.axvline if horizontal else ax.axhline)(0, color=GREY, lw=.9)


def comparison(data):
    fig, axes = plt.subplots(2, 2, figsize=(11.6, 9.5), sharey="row",
                             gridspec_kw={"height_ratios": [1., 1.33]})
    fig.subplots_adjust(left=.185, right=.965, top=.79, bottom=.125, wspace=.10, hspace=.45)
    fig.text(.055, .943, "Mass flux errors before the shock passes", size=21, weight="bold")
    fig.text(.055, .891, "Steps beginning at 0.30–0.55 spacing   •   128 central cells   •   three tiles per mesh", size=12, color=GREY)
    handles = [Patch(facecolor=BLUE, label="Signed mass error"),
               Patch(facecolor=RUST, label="Sum of absolute face errors"),
               Line2D([], [], color=INK, marker="|", label="Tile range")]
    fig.legend(handles=handles, loc="upper left", ncol=3, bbox_to_anchor=(.045, .871), frameon=False)
    names = ("Live", "Inner state", "Outer state", "Inner pressure", "Outer pressure",
             "Inner normal speed", "Outer normal speed", "Inner density", "Outer density")
    choices = ("native", "inner", "outer", "inner_p", "outer_p", "inner_u", "outer_u", "inner_rho", "outer_rho")
    for j, mode in enumerate(MODES):
        ax = axes[0, j]
        style(ax)
        ax.set_title(TITLES[mode], loc="left", size=13.5, weight="bold", pad=10)
        group = pick(data["windows"], window="main", mode=mode)
        for i, zone in enumerate(CLASSES):
            values = pick(group, zone=zone)
            for dx, key, color in ((-.18, "native", BLUE), (.18, "native_abs", RUST)):
                vals = [row[key] for row in values]
                x = i+dx
                ax.bar(x, mean(vals), width=.34, color=color)
                ax.plot([x, x], [min(vals), max(vals)], color=INK, marker="_", lw=1.5)
        ax.set_xticks(range(3), ["Upstream", "Cut", "Downstream"])
        ax.set_ylim(-.121, .121)
        if j == 0:
            ax.set_ylabel("Boundary error", color=GREY)
        ax = axes[1, j]
        style(ax, horizontal=True)
        values = pick(group, zone="upstream")
        for i, method in enumerate(choices):
            vals = [row[method+"_abs"] for row in values]
            ax.barh(i, mean(vals), height=.6, color=RUST if i == 0 else
                    (TEAL if method.startswith("inner") else VIOLET))
            ax.plot([min(vals),max(vals)], [i,i], color=INK, marker="|", lw=1.5)
        ax.set_yticks(range(len(names)), labels=names)
        ax.set(xlim=(0., .135), ylim=(8.6, -.65), xticks=[0., .03, .06, .09, .12])
        ax.set_xlabel("Sum of absolute face errors", color=GREY)
    fig.text(.055, .502, "Upstream faces only", weight="bold", size=13)
    fig.text(.295, .502, "Each bar changes just the named input to the live flux calculation.", color=GREY)
    fig.text(.055, .034, "Mass transfers are divided by 128 h³. Positive signed errors give excess mass to the central cells.", color=GREY)
    return fig


def reversal(data):
    rows = pick(list(timing(data)), event="stage")
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 5.45), sharey=True)
    fig.subplots_adjust(left=.11, right=.965, top=.665, bottom=.225, wspace=.095)
    fig.text(.055, .915, "First reversal of the upstream mass transfer", size=20, weight="bold")
    fig.text(.055, .84, "Each tile’s first half-step with outward transfer despite an inward reference   •   descriptive timing check",
             color=GREY, size=11.6)
    series = [("target", "Exact transfer", TEAL), ("native", "Live transfer", RUST),
              ("inner_p", "Replace inner pressure", BLUE), ("inner", "Replace inner state", VIOLET)]
    fig.legend(handles=[Patch(facecolor=c, label=t) for _, t, c in series], loc="upper left",
               bbox_to_anchor=(.045, .805), ncol=4, frameon=False)
    for j, mode in enumerate(MODES):
        ax = axes[j]
        style(ax)
        ax.set_title(TITLES[mode], loc="left", size=13.4, weight="bold", pad=10)
        subset = pick(rows, mode=mode)
        for i, q in enumerate(subset):
            for m, (key, _, color) in enumerate(series):
                ax.bar(i + .20*(m-1.5), q[key], width=.19, color=color)
        ax.set_xticks(range(len(subset)), labels=[f"{q['seed']}\n{q['stop']:.4f} h" for q in subset])
        ax.set_ylim(-.0068,.0141)
        if j == 0:
            ax.set_ylabel("Signed transfer / (128 h³)", color=GREY)
    fig.text(.055, .085, "Ticks give tile seed and shock travel. All six reversals first appear at a new-mesh prediction.", color=GREY)
    fig.text(.055, .036, "All replacements use the same predicted trajectory and the exact local planar input on the indicated side.", color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    data = verify()
    comparison(data).savefig(folder/"front.png", dpi=165)
    reversal(data).savefig(folder/"reversal.png", dpi=165)
