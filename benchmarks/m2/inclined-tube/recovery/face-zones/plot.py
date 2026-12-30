"""Show conditional axial changes and where each face intervention is felt."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import numpy as np

HERE = Path(__file__).resolve().parent
MASKS = ("local", "core", "rim", "exterior", "outer", "drift")
LABELS = ("None (Local)", "Core", "Rim", "Exterior", "Rim + exterior", "All (Drift)")
REGIONS = ("axis", "interior", "rim", "exterior")
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
BLUE, RED = "#14518e", "#ae422a"


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.7, 5.85), sharey=True,
                               gridspec_kw={"width_ratios": [1., 1.]})
    fig.subplots_adjust(left=.133, right=.962, bottom=.229, top=.73, wspace=.12)
    fig.text(.044, .907, "Which faces drive the first reversal?", weight="bold", fontsize=18)
    fig.text(.044, .835, "Change in axial ratio from 11/1024 to 12/1024. N = 32 minus N = 16, in millionths.",
             fontsize=11, color=TEXT)
    for ax in (a, b):
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=6)
    a.set_title("Net change by faces restored to Drift", fontsize=11.4,
                weight="bold", loc="left", pad=12)
    a.set_yticks(range(6), LABELS)
    a.grid(axis="x", color=GRID, lw=.9)
    a.set_axisbelow(True)
    a.axvline(0, color=TEXT, lw=1)
    net = [report["budgets"][m]["axial"]["net"]*1e6 for m in MASKS]
    padding = .22*(max(net)-min(net))
    a.set_xlim(min(net)-padding, max(net)+padding)
    for j, v in enumerate(net):
        color = RED if v > 0 else BLUE
        a.barh(j, v, height=.54, color=color)
        a.annotate(f"{v:+.3f}", (v, j), xytext=(5 if v > 0 else -5, 0), va="center",
                   ha="left" if v > 0 else "right", textcoords="offset points",
                   fontsize=10, color=color, weight="bold")
    b.set_title("Effect relative to Local by receiving cells", fontsize=11.4,
                weight="bold", loc="left", pad=12)
    zones = report["response"]["regions"]
    rows = [[1e6*zones[c]["net"]["effects"][m] for c in REGIONS] for m in MASKS[1:]]
    values = np.array([[0.]*4]+rows)
    vmax = np.max(np.abs(values))
    cmap = LinearSegmentedColormap.from_list("signed", [BLUE, "#f5f8fa", RED])
    b.imshow(values, cmap=cmap, vmin=-vmax, vmax=vmax, aspect="auto", interpolation="none")
    b.set_xticks(range(4), [s.title() for s in REGIONS])
    for j in range(6):
        for k in range(4):
            v = values[j,k]
            color = "white" if abs(v) > .59*vmax else INK
            b.text(k, j, f"{v:+.3f}" if j else "—", ha="center", va="center",
                   weight="bold" if j else "normal", color=color, fontsize=10)
        b.axhline(j+.5, color="white", lw=1.5)
    for k in range(3):
        b.axvline(k+.5, color="white", lw=1.5)
    b.set_ylim(5.5, -.5)
    fig.text(.044, .091, "Blue marks a negative change and red a positive change. Each row on the right sums to the shift from Local on the left.",
             color=TEXT, fontsize=10)
    fig.text(.044, .046, "The incoming Local field and predictor are fixed at each native step. The two fine responses are added over the coarse interval.",
             color=TEXT, fontsize=10)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    plot(json.loads((HERE / "report.json").read_bytes()), cli.parse_args().output)
