"""Display the archived t = 1/16 measurements on the two grids."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
CASES = (("drift", "#4e6378", "o"), ("jump", "#ad512a", "s"), ("local", "#047565", "D"))
METRICS = (
    ("energy", "Energy retained (%)", 100),
    ("axial", "Axial ratio (×10⁻³)", 1000),
    ("translation", "Translation error (×10⁻³)", 1000),
)
INK, TEXT, GRID = "#102f45", "#495e6d", "#dce6ea"
PAPER, BAND = "#323441", "#dbdce8"


def plot(coarse, fine, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10.5, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 3, figsize=(13.2, 6.5), sharex="col", sharey=True)
    fig.subplots_adjust(left=.123, right=.921, bottom=.207, top=.74, hspace=.31, wspace=.45)
    fig.text(.041, .91, "How the Local magnetic jump transfers to a finer grid",
             fontsize=18, weight="bold")
    fig.text(.041, .852, "Fixed periodic mesh at t = 1/16. Dashes mark Figure 15 estimates and bands span their printed strokes.",
             fontsize=11, color=TEXT)
    for i, (n, report) in enumerate(((16, coarse), (32, fine))):
        scores = fine["comparison"][str(n)]
        for col, (metric, title, scale) in enumerate(METRICS):
            ax = panels[i, col]
            ax.set_ylim(len(CASES)-.48, -.52)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=4, steps=[1, 2, 2.5, 5, 10]))
            ax.set_yticks(range(len(CASES)), [name.title() for name, _, _ in CASES])
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=6)
            ax.grid(axis="y", color=GRID, lw=.9)
            ax.set_axisbelow(True)
            if not col:
                ax.set_ylabel(f"N = {n}", labelpad=19, weight="bold", color=INK)
            if metric in scores:
                paper = scores[metric]
                ax.axvspan(*(x*scale for x in paper["printed_interval"]), color=BAND, zorder=-1)
                ax.axvline(paper["estimate"]*scale, color=PAPER, lw=1.5, linestyle="--")
            for j, (name, color, marker) in enumerate(CASES):
                value = report["frames"][name][-1][metric]*scale
                ax.scatter(value, j, s=78, marker=marker, color=color, edgecolor="white", lw=.9, zorder=3)
                ax.text(1.025, j, f"{value:.4f}", transform=ax.get_yaxis_transform(),
                        va="center", color=color, weight="bold", fontsize=10)
            ax.margins(x=.12)
            if not i:
                ax.set_title(title, fontsize=11.8, loc="left", weight="bold", pad=10)
    fig.text(.041, .099, "Translation error measures the mean vector difference from the translated initial field divided by 0.001.",
             fontsize=10, color=TEXT)
    fig.text(.041, .052, "Readings adapted from Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, Figure 15 (CC BY 4.0).",
             fontsize=9.6, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE.parent/"report.json").read_bytes()),
         json.loads((HERE/"report.json").read_bytes()), parser.parse_args().output)
