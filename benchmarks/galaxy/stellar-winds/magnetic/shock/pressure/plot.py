"""First handoff, first reversal and pressure-only controls on the live mesh."""
import argparse
from pathlib import Path
from statistics import mean

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from handoff import METHODS, MODES, pick, verify

INK = "#14334a"
GREY = "#425c70"
BLUE = "#245c89"
RUST = "#b04e1f"
TEAL = "#00756f"
VIOLET = "#6d5498"
GRID = "#dce6ee"
TITLES = {"flow": "Original offsets   ±0.20 h", "quiet": "Reduced offsets   ±0.02 h"}
plt.rcParams.update({"font.size": 11, "text.color": INK, "xtick.color": GREY, "ytick.color": GREY})


def bar(ax, x, values, color):
    ax.bar(x, mean(values), width=.62, color=color)
    ax.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.5)


def figure(data):
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.2), sharey="row")
    fig.subplots_adjust(left=.095, right=.965, top=.80, bottom=.155, wspace=.105, hspace=.65)
    fig.text(.05, .94, "Where the upstream pressure rises", size=22, weight="bold")
    fig.text(.05, .89, "Pressure across the first handoff   •   128 central cells   •   three tiles per mesh",
             size=12, color=GREY)
    handles = [Patch(facecolor=BLUE, label="Excess over incident pressure"),
               Patch(facecolor=RUST, label="Pressure increment"),
               Line2D([], [], color=INK, marker="_", label="Tile range")]
    fig.legend(handles=handles, loc="upper left", ncol=3, bbox_to_anchor=(.04, .869), frameon=False)
    for j, mode in enumerate(MODES):
        ax, flux = axes[:, j]
        for panel in (ax, flux):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5)
            panel.axhline(0, color=GREY, lw=.9)
        ax.set_title(TITLES[mode], loc="left", size=14, weight="bold", pad=10)
        for k, event in ((0, "first_new"), (4, "next_old")):
            rows = pick(data["events"], mode=mode, event=event)
            bar(ax, k, [r["face"] - r["patch"] for r in rows], BLUE)
        rows = pick(data["handoffs"], mode=mode, step=1)
        for k, field in enumerate(("accepted", "undo_prediction", "refresh"), 1):
            bar(ax, k, [r[field] for r in rows], RUST)
        ax.set_xticks(range(5), ["First new", "Cell\nupdate", "Remove\nprediction", "Refresh\nslope", "Next old"])
        if j == 0:
            ax.set_ylabel("Pressure in incident units", color=GREY)
            flux.set_ylabel("Transfer / (128 h³)", color=GREY)
        rows = pick(data["events"], mode=mode, event="reversal")
        for k, field in enumerate(("target", "native", *METHODS)):
            bar(flux, k, [r[field] for r in rows], (TEAL, RUST, BLUE, BLUE, VIOLET, VIOLET)[k])
        flux.set_xticks(range(6), ["Target", "Live", "No time\nterm", "No slope", "Exact cell", "Exact\nratio"])
    fig.text(.05, .45, "Upstream mass entering the same labels at the first reversal", size=14, weight="bold")
    fig.text(.05, .065, "Top    Add the three increments to the first excess to obtain the next. Inter-step sources are below 10⁻¹⁰.",
             color=GREY)
    fig.text(.05, .029, "Bottom    Each substitution changes only the inner pressure. The two purple bars use the known planar solution.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"handoff.png", dpi=165)
