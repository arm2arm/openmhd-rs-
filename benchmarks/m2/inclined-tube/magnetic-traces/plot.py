"""Draw the short-time endpoints and the published reading intervals."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
CASES = (
    ("short-16.json", "N = 16", ("drift", "mean", "jump", "both")),
    ("short-32.json", "N = 32", ("drift", "mean", "jump", "both")),
    ("axis/report.json", "N = 16, known axis", ("drift", "transverse", "projected", "jump")),
)
COLORS = dict(drift="#1e5084", mean="#078677", jump="#b14b20", both="#7d3463",
              transverse="#067c67", projected="#614394")
INK, TEXT, GRID = "#122e45", "#495e6d", "#dce6ea"
PAPER, BAND = "#323441", "#dbdce8"


def plot(output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10.5, "axes.titlecolor": INK})
    fig, panels = plt.subplots(3, 2, figsize=(12.2, 9.5))
    fig.subplots_adjust(left=.117, right=.907, bottom=.153, top=.827, wspace=.54, hspace=.60)
    fig.text(.044, .938, "The magnetic jump drives the Figure 15 tradeoff",
             fontsize=18.6, weight="bold")
    fig.text(.044, .9, "At t = 1/16, with Drift gas at every face. The last row uses the exact tube direction to split the jump.",
             fontsize=11.4, color=TEXT)
    grids = [json.loads((HERE/file).read_bytes()) for file, _, _ in CASES]
    for col, (metric, title, scale) in enumerate((
            ("energy", "Energy retained (%)", 100),
            ("axial", "Mean axial ratio (×10⁻³)", 1000))):
        values = [[g["frames"][label][-1][metric]*scale for label in names]
                  for g, (_, _, names) in zip(grids, CASES)]
        intervals = [[x*scale for x in g["comparison"][metric]["printed_interval"]] for g in grids]
        lo = min(min(v) for v in values + intervals)
        hi = max(max(v) for v in values + intervals)
        space = (hi-lo)*.085
        for row, grid in enumerate(grids):
            _, caption, names = CASES[row]
            ax = panels[row, col]
            estimate = grid["comparison"][metric]["estimate"]*scale
            ax.axvspan(*intervals[row], color=BAND, zorder=-1)
            ax.axvline(estimate, color=PAPER, lw=1.5, linestyle="--")
            for j, (name, value) in enumerate(zip(names, values[row])):
                ax.scatter(value, j, s=87, color=COLORS[name], edgecolor="white", lw=.9, zorder=3)
                ax.text(1.022, j, f"{value:.4f}", transform=ax.get_yaxis_transform(),
                        va="center", color=COLORS[name], weight="bold", fontsize=10)
            ax.set_xlim(lo-space, hi+space)
            ax.set_ylim(len(names)-.44, -.56)
            ax.xaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
            ax.set_yticks(range(4), [name.title() for name in names])
            ax.spines[:].set_visible(False)
            ax.tick_params(length=0, pad=6)
            ax.grid(axis="y", color=GRID, lw=.9)
            ax.set_axisbelow(True)
            ax.set_title(f"{caption}    ·    {title}", fontsize=11.3,
                         loc="left", weight="bold", pad=10)
    fig.text(.044, .073, "Dashed line and shaded band show the published fixed-grid estimate and the width of the printed stroke.",
             fontsize=10, color=TEXT)
    fig.text(.044, .041, "Readings adapted from Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, Figure 15 (CC BY 4.0).",
             fontsize=9.6, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(parser.parse_args().output)
