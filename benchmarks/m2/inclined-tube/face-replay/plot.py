"""Draw the paired field histories and residuals from the fixed paths."""
import argparse
import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from measure import HERE, archived, require, sha

NAMES = ["drift", "shared", "field", "coupled"]
COLORS = ["#174780", "#058476", "#c64d23", "#7d3463"]
STYLES = ["-", "-", "-", (0, (1.3, 2.8))]
PAPER = "#292532"
INK, TEXT, GRID = "#122e45", "#495e6d", "#dce6ea"


def plot(report, output):
    raw = (HERE.parent/"figure-15/figure-15.csv").read_bytes()
    require(sha(raw) == "28eb05f255719eeb5a49ff3ebf95aa345bd6f344c040c618bd48a9adab2ce17c",
            "different published paths")
    data = list(csv.DictReader(raw.decode().splitlines()))
    history = list(csv.DictReader((HERE/"history.csv").read_text().splitlines()))
    printed = archived("weights/report.json")["groups"]
    groups = report["groups"]
    full = groups["full-16"]
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10.5, "axes.titlecolor": INK})
    fig = plt.figure(figsize=(12.4, 9.1))
    grid = fig.add_gridspec(2, 2, left=.08, right=.963, bottom=.144, top=.765,
                            wspace=.23, hspace=.74, height_ratios=(1.45, 1))
    fig.text(.045, .937, "How the magnetic field changes the next face flux",
             fontsize=18.9, weight="bold")
    fig.text(.045, .891, "Inclined magnetic tube on a fixed grid.  Giving Compact its own field recovers nearly all of the coupled energy loss.",
             fontsize=12, color=TEXT)
    handles = [Line2D([], [], lw=2.5, color=c, ls=style, label=name.title())
               for c, name, style in zip(COLORS, NAMES, STYLES)]
    handles.append(Line2D([], [], color=PAPER, label="Figure 15", ls="--", lw=1.8))
    fig.legend(handles=handles, ncol=5, loc="center left", bbox_to_anchor=(.034, .844),
               frameon=False, handlelength=2.6, columnspacing=2, fontsize=11)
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
        top.set_title(f"N = 16    ·    {units}", loc="left", fontsize=12, weight="bold", pad=11)
        top.set_xlabel("Time in box crossings", labelpad=6)
        top.set_xticks([0., .25, .5, .75, 1.])
        top.set_xlim(-.02, 1.022)
        for k, name in enumerate(NAMES):
            series = full["frames"][name]
            top.plot([float(r["crossings"]) for r in history],
                     [factor*float(r[name+"_"+metric]) for r in history], color=COLORS[k],
                     lw=3.0 if k == 2 else 1.95, ls=STYLES[k])
            top.plot([r["t"] for r in series], [factor*r[metric] for r in series],
                     color=COLORS[k], ls="none", marker="o", ms=8 if k == 2 else 4.5,
                     mfc="white" if k == 2 else COLORS[k], mew=1.2, clip_on=False)
        path = [(float(r["t"]), float(r["ratio"])*factor) for r in data if
                r["panel"] == panel and r["N"] == "16" and r["mesh"] == "fixed"]
        top.plot(*zip(*path), color=PAPER, ls="--", lw=1.9)
        top.plot(*path[-1], color=PAPER, marker="D", ms=4.5)
        if not j:
            top.annotate("Path clipped", path[-1], xytext=(6, 6), textcoords="offset points",
                         color=PAPER, fontsize=9.4)
        bottom.set_title(f"t = 1/16    ·    {delta}", loc="left", fontsize=12, weight="bold", pad=12)
        bottom.set_xticks(range(4), [name.title() for name in NAMES])
        bottom.axhline(0., color=PAPER, ls="--", lw=1.5)
        for n, offset, marker in ((16, -.09, "o"), (32, .09, "^")):
            group = groups[f"short-{n}"]["frames"]
            paper = printed[f"short-{n}"]["reference"]["frames"][-1]["published"][metric]["estimate"]
            gaps = [(group[name][-1][metric]-paper)*factor for name in NAMES]
            bottom.scatter([i+offset for i in range(4)], gaps, color=COLORS, marker=marker, s=70,
                           zorder=3, edgecolor="white", linewidth=.7)
        bottom.margins(x=.12, y=.12)
    fig.text(.045, .071, "●   N = 16      ▲   N = 32      Gaps are measured minus published values.  "
             "Field and Coupled overlap at this scale.", color=TEXT, fontsize=10.4)
    fig.text(.045, .033, "Fixed curves adapted from Springel, Mayer & Pakmor (2026), "
             "arXiv:2609.35989v1, Figure 15 (CC BY 4.0).",
             color=TEXT, fontsize=9.6)
    fig.savefig(output, dpi=165, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE/"report.json").read_bytes()), parser.parse_args().output)
