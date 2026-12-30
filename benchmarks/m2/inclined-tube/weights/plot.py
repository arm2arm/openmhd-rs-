"""Plot measured screen responses and the published fixed-grid paths."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from audit import HERE, WEIGHTS, require, sha

LABELS = ["s / 4", "s (reference)", "1 / 64", "1 / 8", "1", "8"]
COLORS = ["#92a7d2", "#124482", "#00847c", "#e99b22", "#ce552a", "#8e416c"]
PAPER = "#292532"
INK, TEXT, GRID = "#122e45", "#495e6d", "#dce6ea"


def plot(report, output):
    raw = (HERE.parent/"figure-15/figure-15.csv").read_bytes()
    require(sha(raw) == "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c",
            "different published paths")
    data = list(csv.DictReader(raw.decode().splitlines()))
    history = list(csv.DictReader((HERE/"history.csv").read_text().splitlines()))
    groups = report["groups"]
    full = groups["full-16"]
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10.5, "axes.titlecolor": INK})
    fig = plt.figure(figsize=(12.4, 9.1))
    grid = fig.add_gridspec(2, 2, left=.08, right=.963, bottom=.144, top=.765,
                            wspace=.23, hspace=.74, height_ratios=(1.45, 1))
    fig.text(.045, .937, "How projection weight changes the inclined magnetic tube",
             fontsize=18.9, weight="bold")
    fig.text(.045, .891, "Two correction passes per stage.  Each grid shares one evolving gas history across all six weights.",
             fontsize=12, color=TEXT)
    handles = [Line2D([], [], lw=2, marker="o", ms=5, color=c, label=name)
               for c, name in zip(COLORS, LABELS)]
    handles.append(Line2D([], [], color=PAPER, label="Figure 15", ls="--", lw=1.8))
    fig.legend(handles=handles, ncol=7, loc="center left", bbox_to_anchor=(.035, .844),
               frameon=False, handlelength=2, columnspacing=2, fontsize=11)
    for j, (metric, panel, units, factor, delta) in enumerate((
            ("energy", "B2", "Magnetic energy retained (%)", 100., "Energy gap (percentage points)"),
            ("axial", "Bz", "Mean axial ratio (×10⁻³)", 1000., "Axial ratio gap (×10⁻³)"))):
        top = fig.add_subplot(grid[0, j])
        bottom = fig.add_subplot(grid[1, j])
        for ax in (top, bottom):
            ax.set_axisbelow(True)
            ax.grid(color=GRID, lw=.9, axis="y")
            ax.tick_params(length=0, pad=6)
            for s in ax.spines.values():
                s.set_visible(False)
        top.set_title(f"N = 16    /    {units}", loc="left", fontsize=12, weight="bold", pad=11)
        top.set_xlabel("Time in box crossings", labelpad=6)
        top.set_xticks([0., .25, .5, .75, 1.])
        top.set_xlim(-.02, 1.022)
        for k in (0, 2, 3, 4, 5, 1):
            w = WEIGHTS[k]
            series = full["reference"]["frames"] if w == "mesh" else full["weights"][w]["frames"]
            top.plot([float(r["crossings"]) for r in history],
                     [factor*float(r[w+"_"+metric]) for r in history], color=COLORS[k], lw=1.8)
            top.plot([r["t"] for r in series], [factor*r[metric] for r in series],
                     color=COLORS[k], ls="none", marker="o", ms=4.5 if k else 8,
                     mfc="white" if not k else COLORS[k], mew=1.3, clip_on=False)
        path = [(float(r["t"]), float(r["ratio"])*factor) for r in data if
                r["panel"] == panel and r["N"] == "16" and r["mesh"] == "fixed"]
        top.plot(*zip(*path), color=PAPER, ls="--", lw=1.9)
        top.plot(*path[-1], color=PAPER, marker="D", ms=4.5)
        if not j:
            low = min(history, key=lambda r: float(r["eight_energy"]))
            point = (float(low["crossings"]), factor*float(low["eight_energy"]))
            top.annotate(f"{point[1]:.2f}% minimum", point, xytext=(46, -22),
                         textcoords="offset points", color=COLORS[-1], fontsize=9.6,
                         arrowprops=dict(arrowstyle="-", lw=.9, color=COLORS[-1]))
            top.annotate("Path clipped", path[-1], xytext=(6, 6), textcoords="offset points",
                         color=PAPER, fontsize=9.4)
        bottom.set_title(f"t = 1/16    /    {delta}", loc="left", fontsize=12, weight="bold", pad=12)
        bottom.set_xticks(range(6), ["s / 4", "s", *LABELS[2:]])
        bottom.set_xlabel("Weight", labelpad=6)
        bottom.axhline(0., color=PAPER, ls="--", lw=1.5)
        for n, offset, marker in ((16, -.09, "o"), (32, .09, "^")):
            group = groups[f"short-{n}"]
            paper = group["reference"]["frames"][-1]["published"][metric]["estimate"]
            gaps = [(group["weights"][w]["frames"][-1][metric]-paper)*factor for w in WEIGHTS]
            bottom.scatter([i+offset for i in range(6)], gaps, color=COLORS, marker=marker, s=67,
                           zorder=3, edgecolor="white", linewidth=.7)
        bottom.margins(x=.08, y=.12)
    fig.text(.045, .071, "●   N = 16      ▲   N = 32      Gaps are measured minus published values.  "
             "The reference weight s decreases with resolution.", color=TEXT, fontsize=10)
    fig.text(.045, .033, "Fixed curves adapted from Springel, Mayer & Pakmor (2026), "
             "arXiv:2609.35989v1, Figure 15 (CC BY 4.0).  Colored lines overlap for the smallest weights.",
             color=TEXT, fontsize=9.6)
    fig.savefig(output, dpi=165, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE/"report.json").read_bytes()), parser.parse_args().output)
