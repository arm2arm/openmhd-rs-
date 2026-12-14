"""Plot measured advance times only after replaying every scientific trace."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from replay_scaling import DEFAULT, checked, label

INK, MUTED, GRID = "#122e45", "#486176", "#dde6eb"
BLUE, GREEN, ORANGE = "#175d98", "#007d70", "#ba5023"

WEAK = (((2, 1), (16, 1)), ((2, 2), (2, 16)), ((4, 1), (4, 8)))


def seconds(row):
    return row["median_ns"]["advance"]/1e9


def efficiency(rows, low, high):
    small, large = rows[label(8, *low)], rows[label(16, *high)]
    cells = 512//(low[0]*low[1])
    if cells*high[0]*high[1] != 4096:
        raise ValueError("unmatched weak scaling pair")
    return cells, seconds(small)/seconds(large)


def plot(rows, path):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "text.color": INK,
                         "axes.labelcolor": MUTED, "axes.edgecolor": GRID,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.axisbelow": True})
    fig, axes = plt.subplots(1, 3, figsize=(14.6, 5.2), dpi=144, gridspec_kw={"width_ratios": [1.15, 1, 1.15]})
    fig.subplots_adjust(left=.06, right=.978, top=.69, bottom=.26, wspace=.49)
    fig.text(.035, .91, "Moving MHD on two nodes", fontsize=21, weight="bold")
    fig.text(.035, .839, "Peano–Hilbert ownership   /   Alfvén wave with two timestep levels   /   16 fine ticks",
             fontsize=12, color=MUTED)
    for ax, title in zip(axes, ("Strong scaling", "Rank layout at 16 cores", "Weak scaling"), strict=True):
        ax.set_title(title, loc="left", fontsize=13.5, pad=15, weight="bold")
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.tick_params(length=0, pad=7)
        ax.grid(axis="y", color=GRID, lw=.8)

    # Keep trial ranges visible, even where an extra team member slows the run.
    a, b, c = axes
    threads = [1, 2, 4, 8, 16]
    series = [rows[label(16, 2, t)] for t in threads]
    x = range(len(threads))
    y = [seconds(r) for r in series]
    lo = [r["advance_range_ns"][0]/1e9 for r in series]
    hi = [r["advance_range_ns"][1]/1e9 for r in series]
    a.fill_between(x, lo, hi, color=BLUE, alpha=.13)
    a.plot(x, y, color=BLUE, marker="o", lw=2.3, markersize=6.5)
    for i, t in enumerate(y):
        a.annotate(f"{t:.1f}", (i, hi[i]), xytext=(0, 9), textcoords="offset points",
                   ha="center", color=BLUE, weight="bold")
    a.set_xticks(x, [str(t) for t in threads])
    a.set_ylim(0, max(hi)*1.25)
    a.set_xlim(-.35, 4.35)
    a.set_xlabel("Workers per rank  ·  2 ranks  ·  16³", labelpad=10)
    a.set_ylabel("Advance time (s)")
    layouts = [(2, 8), (4, 4), (8, 2), (16, 1)]
    series = [rows[label(16, *pair)] for pair in layouts]
    y = [seconds(row) for row in series]
    bars = b.bar(range(4), y, width=.6, color=GREEN)
    b.bar_label(bars, fmt="%.1f", padding=5, color=GREEN, weight="bold")
    b.set_xticks(range(4), [f"{r}×{w}" for r, w in layouts])
    b.set_ylim(0, 1.25*max(y))
    b.set_ylabel("Advance time (s)")
    b.set_xlabel("Ranks × workers  ·  16³", labelpad=10)

    values = [efficiency(rows, *pair) for pair in WEAK]
    bars = c.bar(range(3), [ratio for cells, ratio in values], width=.54, color=ORANGE)
    c.bar_label(bars, labels=[f"{100*ratio:.1f}%" for _, ratio in values],
                padding=5, color=ORANGE, weight="bold")
    c.set_xticks(range(3), [f"{l[0]}×{l[1]} → {h[0]}×{h[1]}\n{cells} cells/core"
                            for (l, h), (cells, _) in zip(WEAK, values, strict=True)], fontsize=9.5)
    c.set_ylim(0, max(1.05, 1.25*max(ratio for cells, ratio in values)))
    c.yaxis.set_major_formatter(PercentFormatter(1))
    c.set_ylabel("Efficiency")
    c.set_xlabel("Ranks × workers  ·  8³ → 16³", labelpad=8)

    fig.text(.035, .09, "Each time is the median of three trials using the slowest rank. Shading spans the fastest and slowest trials.",
             color=MUTED, fontsize=10)
    fig.text(.035, .04, "Weak efficiency divides the 8³ time by the 16³ time at equal cells per core. All trials matched their serial solution.",
             color=MUTED, fontsize=10)
    fig.savefig(path, facecolor="white", metadata={"Software": "OpenMHD-RS Slurm scaling"})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--data", type=Path, default=DEFAULT)
    args = parser.parse_args()
    plot(checked(args.data), args.output)
