"""Plot the measured matched-time differences without extrapolating clipped paths."""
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
BLUE, TEAL, RED = "#14518e", "#047565", "#ae422a"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
BAND = "#d4e5e9"
GOLD = "#a2630a"


def plot(report, output):
    rows = report["samples"]
    x = [r["t"] for r in rows]
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 2, figsize=(12, 9.1))
    fig.subplots_adjust(left=.085, right=.965, bottom=.185, top=.805, hspace=.587, wspace=.23)
    fig.text(.04, .94, "Local gives the opposite axial ordering to Figure 15", fontsize=19, weight="bold")
    fig.text(.04, .895, "The flow crosses one coarse cell and two fine cells in x and y over the same time on fixed meshes.",
             fontsize=11, color=TEXT)
    for ax in panels.flat:
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.set_xlim(0, 1/16)
        ax.set_xticks([i/64 for i in range(5)], ["0", "1/64", "1/32", "3/64", "1/16"])
        ax.axvline(1/32, color="#a6b9c3", lw=.9, zorder=-1)
    for col, (metric, label, factor) in enumerate((
            ("energy", "Magnetic energy retained (%)", 100), ("axial", "Axial ratio (×10⁻³)", 1000))):
        ax = panels[0, col]
        ax.set_title(label, fontsize=11.8, weight="bold", loc="left", pad=10)
        for k, color in enumerate((BLUE, RED)):
            ax.plot(x, [r[metric]["local"]["values"][k]*factor for r in rows], color=color, lw=2.2)
            records = [(r["t"], r[metric]["paper"][k]) for r in rows if r[metric]["paper"][k]]
            xx, yy = zip(*records)
            center, lo, hi = [[factor*v for v in column] for column in zip(*yy)]
            ax.fill_between(xx, lo, hi, color=color, alpha=.12, lw=0)
            ax.plot(xx, center, ls="--", color=color, lw=1.6)
    fig.legend(handles=[Line2D([], [], color=BLUE, lw=2.4, label="N = 16"),
                        Line2D([], [], color=RED, lw=2.4, label="N = 32"),
                        Line2D([], [], color=INK, lw=2.4, label="Local"),
                        Line2D([], [], color=INK, lw=1.5, ls="--", label="Figure 15 with printed strokes")],
               frameon=False, loc="center", ncol=4, bbox_to_anchor=(.5, .489))
    ax, bx = panels[1]
    ax.set_title("Fine minus coarse axial ratio (×10⁻³)", fontsize=11.8, weight="bold", loc="left", pad=10)
    bx.set_title("Axial difference and phase bounds (×10⁻³)", fontsize=11.8, weight="bold", loc="left", pad=10)
    for k, (color, title) in enumerate(((INK, "Local"), (TEAL, "Target"), (GOLD, "Recovery"))):
        values = [r["axial"]["local"]["delta"][k]*1000 for r in rows]
        ax.plot(x, values, color=color, lw=2.3 if k == 0 else 1.8, label=title)
    pts = [(r["t"], r["axial"]["paper"]) for r in rows if all(r["axial"]["paper"])]
    ax.plot([v for v, _ in pts], [(b[0]-a[0])*1000 for _, (a, b) in pts],
            color=RED, ls="--", lw=1.8, label="Figure 15")
    line, residual, low, high = [[v*1000 for v in col] for col in
                                  zip(*(r["axial"]["local"]["phase_split"] for r in rows))]
    bx.fill_between(x, low, high, color=BAND, lw=0)
    curve, = bx.plot(x, [r["axial"]["local"]["delta"][0]*1000 for r in rows], color=INK, lw=2.3)
    base, = bx.plot(x, line, ls="--", lw=1.8, color=BLUE)
    for panel in (ax, bx):
        panel.axhline(0, color=TEXT, lw=.8)
    ax.legend(loc="upper center", bbox_to_anchor=(.5, -.11), ncol=4, frameon=False,
              fontsize=9, columnspacing=1.15, handlelength=2)
    bx.legend(handles=[curve, base, Patch(facecolor=BAND)], labels=["Local", "Cell chords", "Residual envelope"],
              loc="upper center", bbox_to_anchor=(.5, -.11), ncol=3, frameon=False, fontsize=9.2)
    fig.text(.04, .077, "Time is in box crossings. The envelope permits every residual within each traversal, including curvature as well as phase.",
             fontsize=9.7, color=TEXT)
    fig.text(.04, .038, "Readings adapted from Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, Figure 15 (CC BY 4.0).",
             fontsize=9.6, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE/"report.json").read_bytes()), parser.parse_args().output)
