"""Plot the frozen-target attribution and the live field-rule endpoints."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
CASES = ("drift", "jump", "transverse", "projected", "local", "global")
COLORS = ("#4e6378", "#ad512a", "#7d3560", "#59447e", "#047565", "#0c5994")
INK, TEXT, GRID = "#102f45", "#495e6d", "#dce6ea"
PAPER, BAND = "#323441", "#dbdce8"


def format_axes(ax, names):
    ax.set_ylim(len(names)-.44, -.56)
    ax.xaxis.set_major_locator(MaxNLocator(nbins=5, steps=[1, 2, 2.5, 5, 10]))
    ax.set_yticks(range(len(names)), [k.title() for k in names])
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    ax.grid(axis="y", color=GRID, lw=.9)
    ax.set_axisbelow(True)


def point(ax, i, value, color, label):
    ax.scatter(value, i, s=85, color=color, edgecolor="white", lw=.9, zorder=3)
    ax.text(1.025, i, label, transform=ax.get_yaxis_transform(),
            va="center", color=color, weight="bold", fontsize=10)


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10.5, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 2, figsize=(12.2, 8.6), height_ratios=(6, 5))
    fig.subplots_adjust(left=.117, right=.907, bottom=.16, top=.81, wspace=.55, hspace=.51)
    fig.text(.044, .938, "How curl recovery changes the inclined tube", fontsize=18.6, weight="bold")
    fig.text(.044, .894, "Fixed 16 × 16 × 32 mesh at t = 1/16. Local and Global infer magnetic directions from the live field.",
             fontsize=11.4, color=TEXT)
    for col, (metric, title, scale) in enumerate((
            ("energy", "Magnetic energy retained (%)", 100),
            ("axial", "Mean absolute axial ratio (×10⁻³)", 1000))):
        top = panels[0, col]
        format_axes(top, CASES)
        paper = report["comparison"][metric]
        top.axvspan(*(x*scale for x in paper["printed_interval"]), color=BAND, zorder=-1)
        top.axvline(paper["estimate"]*scale, color=PAPER, lw=1.5, linestyle="--")
        for i, (name, color) in enumerate(zip(CASES, COLORS)):
            value = report["frames"][name][-1][metric]*scale
            point(top, i, value, color, f"{value:.4f}")
        top.set_title(title, fontsize=11.8, loc="left", weight="bold", pad=10)
        top.margins(x=.08)
    for col, (keys, title) in enumerate((
            (("null", "longitudinal"), "Projection onto curl range (P − T)"),
            (("screen_net",), "Two screened passes vs. projection (F − P)"))):
        ax = panels[1, col]
        format_axes(ax, CASES[1:])
        ax.axvline(0, color=PAPER, lw=1.1)
        for i, (name, color) in enumerate(zip(CASES[1:], COLORS[1:])):
            row = report["recovery"][name]["changes"]["axial"]
            value = sum(row[k] for k in keys)*1000
            point(ax, i, value, color, f"{value:+.5f}")
        ax.margins(x=.09)
        ax.set_title(title, fontsize=11, loc="left", weight="bold", pad=10)
    fig.text(.044, .086, "Dashes mark Figure 15 estimates and bands span printed strokes. Bottom panels sum signed axial changes (×10⁻³).",
             fontsize=10, color=TEXT)
    fig.text(.044, .046, "Readings adapted from Springel, Mayer & Pakmor (2026), arXiv:2609.35989v1, Figure 15 (CC BY 4.0).",
             fontsize=9.6, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE/"report.json").read_bytes()), parser.parse_args().output)
