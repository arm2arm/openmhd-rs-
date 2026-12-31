"""Show the signed rim share, separated by operator and grid."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
BLUE, TEAL = "#18558a", "#067565"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
OPS = ("cell_ls", "face_mean", "face_limited")


def plot(output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": INK, "font.size": 10, "axes.titlecolor": INK})
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2))
    fig.subplots_adjust(left=.145, right=.965, bottom=.315, top=.725, wspace=.12)
    fig.text(.046, .917, "Where the extra mean-square divergence occurs", weight="bold", fontsize=17)
    fig.text(.046, .842, "Rim cells’ share of the change from Local on all faces to Local only on rim faces",
             color=TEXT, fontsize=11)
    for ax, n in zip(axes, (16, 32)):
        data = json.loads((HERE/f"n{n}.json").read_bytes())
        ax.set_title(f"N = {n}", weight="bold", fontsize=12, loc="left")
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
        ax.set_axisbelow(True)
        ax.set_yticks([2, 1, 0], ["Linear fit", "Arithmetic faces", "Limited faces"] if n == 16 else [])
        ax.set_xticks([-100, -50, 0, 50, 100], ["−100%", "−50%", "0%", "50%", "100%"])
        ax.set_xlim(-175, 140)
        ax.set_ylim(-.48, 2.48)
        ax.grid(axis="x", color=GRID, lw=.9)
        ax.axvline(0, color=TEXT, lw=1.1)
        for w, y, color in zip(data["windows"], (.16, -.16), (BLUE, TEAL)):
            for i, op in enumerate(OPS):
                at = 2-i+y
                part = w["operators"][op]["partitions"]["opening"]["regions"]["rim"]
                share = 100*part["share"]
                ax.barh(at, share, height=.28, color=color, label=f"Tick {w['tick']}" if i == 0 else None)
                label = f"{share:+.1f}%".replace("-", "−")
                ax.text(share+(5 if share >= 0 else -5), at, label, fontsize=9.4,
                        ha="left" if share >= 0 else "right", va="center", color=color, weight="bold")
    fig.legend(*axes[0].get_legend_handles_labels(), loc="lower center",
               bbox_to_anchor=(.5, .127), ncol=2, frameon=False, handlelength=1.4)
    fig.text(.046, .082, "Negative values mean the rim offsets an increase elsewhere. Above 50%, the rim contributes more than the rest.",
             fontsize=10, color=TEXT)
    fig.text(.046, .028, "Cells are grouped by distance to the advected axis at the beginning of each interval.",
             fontsize=9.3, color=TEXT)
    fig.savefig(output, dpi=155)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    plot(parser.parse_args().output)
