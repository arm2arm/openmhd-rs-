#!/usr/bin/env python3
"""Plot measured frames and the frozen-state seam bound. Requires Matplotlib."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FormatStrFormatter

HERE = Path(__file__).resolve().parent
INK, MUTED, GRID = "#162d42", "#4d6477", "#dce5eb"
COLORS = {8: "#865492", 16: "#c75d15", 32: "#00786f"}


def panels(title, subhead, labels):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": MUTED,
                         "axes.edgecolor": "#a7bac5", "axes.spines.top": False, "axes.spines.right": False})
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.65))
    fig.subplots_adjust(left=.07, right=.965, bottom=.21, top=.7, wspace=.23)
    fig.text(.055, .92, title, size=20, weight="bold")
    fig.text(.055, .85, subhead, color=MUTED, size=12)
    for ax, label in zip(axes, labels):
        ax.set_title(label, loc="left", pad=14, fontsize=12, weight="bold")
        ax.tick_params(length=0, pad=7)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.set_axisbelow(True)
    return fig, axes


def save(fig, path):
    fig.savefig(path, facecolor="white", dpi=150, metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


def history():
    import ladder

    ladder.ladder()
    fig, (left, right) = panels(
        "Rotating cloud with a work-constrained gravity kick",
        "Vertical guide field  ·  Positive rotation  ·  64 steps to t = 1/8  ·  Isolated gravity and periodic gas",
        ("Peak density / box mean", "Closing impulse / unmodified impulse"))
    for n, color in COLORS.items():
        folder = HERE/("fine" if n == 32 else "steps-64")
        row = json.loads((folder/f"guide-plus-{n}.txt").read_bytes())
        for ax, offset, series in ((left, 0, row["density_ratio"]),
                                   (right, 1, [p["scale"] for p in row["projection"]])):
            x = [i*row["dt"] for i in range(offset, 65)]
            ax.plot(x, series, color=color, lw=2.3)
            ax.scatter(x[-1], series[-1], color=color, s=24, zorder=3)
            ax.annotate(f"{series[-1]:.3f}", (x[-1], series[-1]), xytext=(6, 0),
                        textcoords="offset points", va="center", color=color, weight="bold", fontsize=10,
                        bbox=dict(boxstyle="square,pad=.03", fc="white", ec="none"))
    for ax in (left, right):
        ax.set_xticks([0., .025, .05, .075, .1, .125], ["0", ".025", ".050", ".075", ".100", ".125"])
        ax.set_xlim(0, .145)
        ax.set_xlabel("Time in code units", labelpad=9)
    left.axhline(3.3, xmax=.85, color=MUTED, ls="--", lw=1.1)
    left.text(.004, 3.325, "3.3 threshold", color=MUTED, size=10, va="bottom")
    left.set_ylim(bottom=2.1, top=max(3.9, left.get_ylim()[1]+.05))
    right.set_ylim(.4, 1.03)
    right.axhline(1, color=MUTED, ls="--", lw=1.1)
    right.text(.004, .98, "Unmodified", color=MUTED, size=10, va="top")
    fig.legend(handles=[Line2D([], [], lw=3, color=color, label=f"{n}³ cells")
                        for n, color in COLORS.items()], loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(.5, .012), columnspacing=3.5)
    save(fig, HERE/"cloud.png")


def boundary():
    import capacity

    capacity.review()
    deficits = json.loads((HERE/"deficit.json").read_bytes())
    bounds = json.loads((HERE/"capacity.json").read_bytes())
    fig, axes = panels(
        "How much energy can the boundary pairs recover?",
        "Original face-work states  ·  Vertical guide field  ·  Positive rotation  ·  Energy per step in 10⁻⁴ code units",
        ("8³ cells", "16³ cells"))
    for n, ax in zip((8, 16), axes):
        key = f"face-guide-plus-{n}"
        target = [r[deficits["columns"].index("deficit")]*1e4 for r in deficits["values"][key]]
        cap = [r[bounds["columns"].index("capacity")]*1e4 for r in bounds["values"][key]]
        excluded = bounds["summary"][key]["excluded_steps"]
        x = range(1, 33)
        ax.axvspan(excluded[0]-.5, 32, color="#faebe2")
        ax.plot(x, target, color=INK, lw=2.4)
        ax.plot(x, cap, color="#00786f", lw=2.4, ls="--")
        ax.text(.36, .86, f"Insufficient on {len(excluded)} of 32 steps", transform=ax.transAxes,
                color="#9b4416", weight="bold", size=11)
        ax.set_xticks([1, 8, 16, 24, 32])
        ax.set_xlim(1, 32)
        ax.set_ylim(0, max(target)*1.25)
        ax.yaxis.set_major_formatter(FormatStrFormatter("%.1f"))
        ax.set_xlabel("Step", labelpad=9)
    fig.legend(handles=[Line2D([], [], lw=2.5, color=INK, label="Required kinetic energy reduction"),
                        Line2D([], [], lw=2.5, ls="--", color="#00786f", label="Maximum from closing seam impulses")],
               loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(.5, .012), columnspacing=3.)
    save(fig, HERE/"boundary.png")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("figure", choices=("boundary", "cloud"))
    (history if cli.parse_args().figure == "cloud" else boundary)()
