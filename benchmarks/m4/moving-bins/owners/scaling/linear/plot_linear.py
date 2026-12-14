"""Compare only paired layouts that passed the physical and checkpoint checks."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter

from replay_linear import DEFAULT, checked
from plot_scaling import BLUE, GREEN, INK, MUTED, GRID


def plot(rows, path):
    groups = [rows[f"r{n}"] for n in (2, 4, 8, 16)]
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                         "axes.labelcolor": MUTED, "axes.edgecolor": GRID,
                         "xtick.color": MUTED, "ytick.color": MUTED, "axes.axisbelow": True})
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.7, 5.3), dpi=144, width_ratios=(1.34, 1))
    fig.subplots_adjust(left=.058, right=.97, top=.69, bottom=.25, wspace=.28)
    fig.text(.035, .91, "Local linear fits on a moving mesh", fontsize=20, weight="bold")
    fig.text(.035, .838, "16³ Alfvén wave    /    two nodes    /    16 cores    /    two timestep levels",
             fontsize=12, color=MUTED)
    for ax, title in ((a, "Time to advance 16 ticks (s)"), (b, "Linear fit pairs avoided on 12 ticks")):
        ax.set_title(title, loc="left", fontsize=13.2, pad=14, weight="bold")
        ax.spines[["top", "left", "right"]].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.grid(axis="y", color=GRID, lw=.8)
        ax.set_xticks(range(4), ["2 × 8", "4 × 4", "8 × 2", "16 × 1"])
        ax.set_xlabel("MPI ranks × workers per rank", labelpad=8)
    for key, label, offset, color in (("fits", "Full linear", -.19, BLUE), ("linear", "Local linear", .19, GREEN)):
        samples = [v[key] for v in groups]
        x = [k+offset for k in range(4)]
        medians = [v["advance"] for v in samples]
        errors = [[abs(v["advance"]-v["advance_range"][i]) for v in samples] for i in (0, 1)]
        a.bar(x, medians, width=.34, color=color, label=label, yerr=errors,
              error_kw=dict(ecolor=INK, capsize=3, linewidth=1.2))
        for t, v in zip(x, samples, strict=True):
            a.annotate(f"{v['advance']:.1f}", (t, v["advance_range"][1]), ha="center",
                       xytext=(0, 6), textcoords="offset points", color=color, weight="bold", fontsize=10)
    a.legend(loc="upper left", frameon=False, ncol=2, fontsize=10, handlelength=1.3, borderaxespad=.25)
    a.set_ylim(0, 1.28*max(v[k]["advance_range"][1] for v in groups for k in ("fits", "linear")))
    avoided = [1-v["linear"]["fits"]/v["fits"]["fits"] for v in groups]
    bars = b.bar(range(4), avoided, width=.54, color=GREEN)
    b.bar_label(bars, labels=[f"{v:.1%}" for v in avoided], padding=5, color=GREEN, weight="bold")
    b.set_ylim(0, 1.02)
    b.yaxis.set_major_formatter(PercentFormatter(1))
    fig.text(.035, .043, "Median and range of three trials. Both modes use local quadratic fits and rebuild all fits on the four synchronized ticks.",
             color=MUTED, fontsize=10.5)
    fig.savefig(path, facecolor="white", metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(checked(DEFAULT), parser.parse_args().output)
