"""Recompute the direct-pair measurements before plotting the endpoint experiment."""
import argparse
import json
import lzma
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from transfer import DEFAULT, LEVELS, analyze, require, sha


def measurements():
    seal = json.loads((DEFAULT/"checks.json").read_bytes())
    raw = (DEFAULT/"transfers.json.xz").read_bytes()
    require(sha(raw) == seal["archive"], "archive checksum")
    runs = json.loads(lzma.decompress(raw))["runs"]
    rows = []
    for n in LEVELS:
        key = f"direct-{n}"
        result = analyze(runs[key], "direct", n)
        require(result["trace"] == seal["results"][key]["trace"], "direct trajectory")
        rows.append(result["totals"])
    return rows


def plot(path):
    rows = measurements()
    ink, muted = "#122e42", "#4b6477"
    colors = ["#146482", "#bd561c"]
    labels = ["Solver trajectory", "Recomputed endpoints only"]
    fig, axes = plt.subplots(1, 2, figsize=(11.6, 5.55))
    fig.subplots_adjust(left=.078, right=.975, top=.69, bottom=.225, wspace=.23)
    fig.text(.052, .91, "How gas work affects energy and pressure", fontsize=20,
             weight="bold", color=ink)
    fig.text(.052, .85, "27 moving gas cells and 64 live particles  /  direct particle pairs"
             "  /  one Voronoi contact  /  H = 1/256", fontsize=11, color=muted)
    series = [
        [[1e6*row[key] for row in rows] for key in ("total", "remainder")],
        [[1000*(1-row[key]["min_ratio"]) for row in rows] for key in ("original", "adjusted")],
    ]
    titles = ["Signed energy change over 2H (10⁻⁶ box units)",
              r"Largest drop in $P/ρ^\gamma$ per interval (‰)"]
    for ax, values, title in zip(axes, series, titles, strict=True):
        ax.set_title(title, loc="left", fontsize=12, color=ink, weight="bold", pad=12)
        ax.spines[:].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dde6ed", linewidth=.85)
        ax.tick_params(length=0, pad=6, colors=muted)
        for k, data in enumerate(values):
            bars = ax.bar([i+(k-.5)*.352 for i in range(len(rows))], data, width=.326,
                          color=colors[k], label=labels[k])
            ax.bar_label(bars, labels=[f"{v:.3g}" for v in data], padding=4,
                         color=colors[k], fontsize=10, weight="bold")
        ax.set_xticks(range(len(rows)), ["H", "H/2", "H/4"])
        ax.set_xlabel("Gravity timestep", color=muted, labelpad=6)
        ax.set_ylim(0, max(map(max, values))*1.18)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="center left",
               bbox_to_anchor=(.042, .788), frameon=False, ncol=2, labelcolor=ink, fontsize=11)
    fig.text(.052, .064, "The trial uses a shared face potential at fixed impulses. Each interval"
             " starts from the solver state.", color=muted, fontsize=10.5)
    fig.text(.052, .025, "Mass crosses cell boundaries. A local change in the pressure ratio alone"
             " cannot establish entropy loss.", color=muted, fontsize=10.5)
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(parser.parse_args().output)
