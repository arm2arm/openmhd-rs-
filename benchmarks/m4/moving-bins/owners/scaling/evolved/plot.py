"""Plot corrected rest-frame magnetic errors and the discrete divergence diagnostics."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from archive import GRID, REVISED, catalogue


def figure(output):
    _, reports = catalogue(REVISED)

    def series(field, op=None, windows=4):
        values = [reports[f"n{n}-w{windows}-rest"]["report"]["states"][-1][field] for n in GRID]
        return [v[op]["volume_rms"] for v in values] if op else values

    ink, dark, muted = "#172f49", "#273d52", "#526776"
    blue, amber, green = "#1561b0", "#ba5117", "#007769"
    plt.rcParams.update({"font.size": 10, "text.color": ink, "axes.labelcolor": dark,
                         "axes.edgecolor": "#c0cad4", "xtick.color": dark, "ytick.color": dark})
    fig, grid = plt.subplots(2, 2, figsize=(11.6, 8))
    fig.subplots_adjust(left=.089, right=.965, bottom=.125, top=.79, wspace=.23, hspace=.51)
    fig.text(.045, .945, "Magnetic error on moving Voronoi cells", weight="bold", fontsize=19)
    fig.text(.045, .898, "Oblique travelling Alfvén wave   /   t = 1/512   /   two gas timestep levels   /   volume-weighted RMS",
             color=muted, fontsize=11)
    styles = [("measured", "Numerical", blue, "o"), ("analytic", "Analytic cell means", amber, "s"),
              ("difference", "Pointwise difference", green, "D")]
    for ax in grid.flat:
        ax.set_xticks(GRID)
        ax.set_xlim(6, 34)
        ax.grid(axis="y", color="#e1e7eb")
        ax.set_axisbelow(True)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(length=0, pad=6)
    field = grid[0, 0]
    field.set_title("Magnetic field error", loc="left", weight="bold", pad=10)
    field.semilogy(GRID, series("field"), "-o", lw=2.2, color=blue, ms=7.5, label="16 ticks")
    field.semilogy(GRID, series("field", windows=8), "--x", lw=1.6, color=amber, ms=8, mew=2, label="32 ticks")
    field.legend(loc="upper right", frameon=False)
    for ax, op, label in zip(list(grid.flat)[1:], ["linear", "mean", "limited"],
                             ["Divergence from the linear fit", "Divergence from face averages",
                              "Divergence from limited face values"], strict=True):
        ax.set_title(label, loc="left", weight="bold", pad=10)
        for key, name, color, marker in styles:
            ax.plot(GRID, series(key, op), marker=marker, lw=2.1, ms=6, color=color, label=name)
        ax.set_ylim(0, .30)
    for ax in grid[1]:
        ax.set_xlabel("Cells per axis")
    handles, labels = grid[0, 1].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, loc="center right", bbox_to_anchor=(.973, .855),
               ncol=3, columnspacing=1.3, handlelength=2)
    fig.text(.045, .031, "The two field-error curves nearly coincide. Divergence panels use the 16-tick solution and the same discrete operator for both fields.",
             fontsize=10, color=muted)
    fig.savefig(output, dpi=145, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    figure(parser.parse_args().output)
