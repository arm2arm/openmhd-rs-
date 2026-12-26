#!/usr/bin/env python3
"""Plot the complete recorded histories without temporal smoothing."""
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from summary import verify


def draw(rows, target):
    ink, muted = "#172a40", "#4d637a"
    plt.rcParams.update({"font.size": 12, "text.color": ink, "axes.labelcolor": muted,
                         "axes.edgecolor": "#cbd7e0", "xtick.color": muted, "ytick.color": muted})
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.3), dpi=150, sharex=True)
    fig.subplots_adjust(left=.085, bottom=.105, right=.97, top=.806, wspace=.22, hspace=.36)
    fig.text(.085, .93, "How stellar feedback changes a rotating disc", fontsize=22, weight="bold")
    fig.text(.085, .879, "One matched pair  •  Samples every 5 Myr  •  Gas rates in two 0.5 kpc layers centred at ±1 kpc",
             fontsize=12, color=muted)
    styles = [("Thermal only", "#006b99", (0, (4, 2))), ("With winds", "#b4411f", "-")]
    keys = [("sfr", "Star formation"), ("a2_inner", "Strength of the stellar bar"),
            ("out", "Gas moving away from the plane"), ("in", "Gas moving toward the plane")]
    for ax, (key, title) in zip(axes.flat, keys):
        ax.set_title(title, fontsize=15, loc="left", pad=10, color=ink, weight="bold")
        ax.set_ylabel("Aligned A₂" if key == "a2_inner" else "Solar masses per year")
        ax.set_xlim(0, 500)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e2e8ee", linewidth=.8)
        ax.tick_params(length=0, pad=6)
        for data, (_, colour, style) in zip(rows, styles):
            ax.plot([r["gyr"]*1000 for r in data], [r[key] for r in data],
                    color=colour, lw=2., linestyle=style)
        ax.set_ylim(bottom=0)
        if key == "a2_inner":
            ax.axhline(.2, color=muted, lw=1, ls=":", zorder=-1)
            ax.text(8, .215, "0.2 threshold", fontsize=10, color=muted)
    for ax in axes[1]:
        ax.set_xlabel("Time (Myr)")
    fig.legend(handles=[Line2D([], [], lw=2.7, color=c, ls=l, label=k) for k, c, l in styles],
               loc="upper right", bbox_to_anchor=(.98, .97), frameon=False, handlelength=2.8)
    fig.savefig(target)
    plt.close(fig)


if __name__ == "__main__":
    draw([verify(Path(sys.argv[1]) / f"{c}.tsv") for c in ("thermal", "kinetic")], sys.argv[2])
