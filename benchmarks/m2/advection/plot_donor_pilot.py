"""Plot the fields and all three divergence ratios from the four-pair F01 pilot."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from compare_donor_pilot import CASES, COMOVING, DEFORMING, DIVERGENCE, FIXED, decide


def plot(decision, output):
    pairs = decision["pairs"]
    if decide(pairs) != decision:
        raise ValueError("pilot verdict differs from the archived pairs")
    original, compact = "#40588b", "#0d806f"
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 4.8))
    fig.subplots_adjust(left=.17, right=.965, top=.74, bottom=.2, wspace=.55)

    def comparison(ax, data, labels):
        for y, ((a, b), label) in enumerate(zip(data, labels)):
            ax.plot([a, b], [y, y], color="#c1c9ce", lw=2.2, zorder=1)
            ax.scatter(a, y, marker="o", color=original, s=68, zorder=3)
            ax.scatter(b, y, marker="D", color=compact, s=55, edgecolors="white", linewidths=.65, zorder=4)
        ax.set_yticks(range(len(labels)), labels)
        ax.set_ylim(len(labels) - .45, -.55)
        ax.set_xlim(left=0, right=1.12 * max(value for row in data for value in row))
        ax.xaxis.grid(True, color="#e7ebee", linewidth=.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color("#9da8b3")
        ax.tick_params(axis="both", length=0, pad=7, colors="#263543", labelsize=10)
        ax.xaxis.label.set_color("#263543")

    roles = ("baseline", "compact")
    field = [[pairs[k][r]["relative_l1"] for r in roles] for k in (*FIXED, DEFORMING)]
    comparison(axes[0], field, ["Fixed · 8³", "Fixed · 16³", "Deforming · 8³"])
    axes[0].set_xlabel("Magnetic L₁ error / analytic field amplitude", fontsize=10, labelpad=10)
    axes[0].set_title("Field error after one crossing", loc="left", fontsize=13, fontweight="bold", pad=14)
    ratios = [[pairs[FIXED[1]][r]["dimensional_rms"][m] / pairs[FIXED[0]][r]["dimensional_rms"][m]
               for r in roles] for m in DIVERGENCE]
    comparison(axes[1], ratios, ["Cell LS", "Arithmetic face", "Limited face"])
    axes[1].set_xlim(right=max(1.13, axes[1].get_xlim()[1]))
    axes[1].axvline(1., color="#866a48", lw=1.1, ls="--", zorder=2)
    axes[1].set_xlabel("Divergence RMS at 16³ / RMS at 8³", fontsize=10, labelpad=10)
    axes[1].set_title("Divergence on the fixed mesh", loc="left", fontsize=13, fontweight="bold", pad=14)
    fig.text(.045, .925, "Transport of the vector potential", fontsize=21, color="#172635", fontweight="bold")
    fig.text(.045, .855, "Periodic Voronoi meshes   ·   t = 1   ·   zero background field", color="#495a67", fontsize=11)
    legend = [Line2D([], [], color=color, marker=marker, ls="", markersize=7, label=label)
              for color, marker, label in ((original, "o", "Original donor"), (compact, "D", "Compact donor"))]
    fig.legend(handles=legend, loc="upper right", bbox_to_anchor=(.98,.957), ncol=2, frameon=False, fontsize=10)
    fig.text(.045,.048,"Fixed jitter seed 2026112701  ·  Deforming seed 20261122  ·  All three divergence ratios must be below 1.",
             color="#495a67",fontsize=9)
    fig.savefig(output, dpi=160, facecolor="white")
    plt.close(fig)
    return dict(cases=list(CASES), fields=field, divergence_ratios=ratios,
                rigid_fields_identical=pairs[COMOVING]["identical_discrete_endpoint"], pilot_passed=decision["pilot_passed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("decision", type=Path)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    body = args.decision.read_bytes()
    report = plot(json.loads(body), args.image)
    report.update(input_sha256=hashlib.sha256(body).hexdigest(), png_sha256=hashlib.sha256(args.image.read_bytes()).hexdigest())
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
