"""Visualize pooled mass errors and their upstream, cut and downstream contributions."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch

from joint import CANDIDATES, CLASSES, MODES, pick, verify

INK = "#13354d"
GREY = "#425c70"
BLUE = "#245c89"
RUST = "#b04e1f"
TEAL = "#00756f"
VIOLET = "#6d5498"
GRID = "#dce6ee"
TITLES = {"flow": "Original offsets   ±0.20 h", "quiet": "Reduced offsets   ±0.02 h"}
METHODS = ("native", *CANDIDATES)
NAMES = ("Native", "Area", "Margin", "Balanced", "Mixed")
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": GREY, "ytick.color": GREY})


def figure(data):
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.5), sharey="row")
    fig.subplots_adjust(left=.095, right=.965, top=.79, bottom=.125, wspace=.105, hspace=.66)
    fig.text(.05, .94, "Tracking two shock fronts from the incoming streams",
             size=20, weight="bold")
    fig.text(.05, .89, "Mass errors across all boundary faces   •   steps starting at 0.30–0.65 spacing   •   three tiles per mesh",
             size=11.8, color=GREY)
    shown = [Patch(color=RUST, label="Signed error"), Patch(color=BLUE, label="Sum of absolute face errors")]
    fig.legend(handles=shown, loc="upper left", ncol=2, bbox_to_anchor=(.04, .873), frameon=False)
    for j, mode in enumerate(MODES):
        ax, flux = axes[:, j]
        for panel in (ax, flux):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5)
            panel.axhline(0, color=GREY, lw=.9)
            panel.set_xticks(range(len(NAMES)), NAMES)
        ax.set_title(TITLES[mode], loc="left", size=14, weight="bold", pad=10)
        for k, method in enumerate(METHODS):
            rows = pick(data["windows"], window="wide", mode=mode, method=method)
            all_faces = pick(rows, zone="all")
            for offset, field, color in ((-.18, "mass", RUST), (.18, "absolute", BLUE)):
                values = [q[field] for q in all_faces]
                x = k+offset
                ax.bar(x, mean(values), width=.34, color=color)
                ax.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.5)
            for i, (zone, color) in enumerate(zip(CLASSES, (TEAL, VIOLET, RUST))):
                values = [q["mass"] for q in pick(rows, zone=zone)]
                x = k + (i-1)*.24
                flux.bar(x, mean(values), width=.22, color=color)
                flux.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.3)
        if j == 0:
            ax.set_ylabel("Mass error / (128 h³)", color=GREY)
            flux.set_ylabel("Signed error / (128 h³)", color=GREY)
    fig.text(.05, .46, "Signed contributions in the same window", size=14, weight="bold")
    shown = [Patch(color=c, label=name.title()) for c, name in zip((TEAL, VIOLET, RUST), CLASSES)]
    fig.legend(handles=shown, loc="upper left", ncol=3, bbox_to_anchor=(.04, .444), frameon=False)
    fig.text(.05, .056, "Positive errors add excess mass to the central group. Whiskers span the three tiles. The native trajectories are held fixed.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"joint.png", dpi=165)
