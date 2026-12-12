"""Static force, timestep and two-node timing evidence from the stored receipts."""

import csv
import gzip
import hashlib
import json
import statistics
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator

HERE = Path(__file__).resolve().parent
DATA = HERE.parents[2] / "tests/reference/c1_treepm"
BG, WHITE, PALE, GRID = "#071421", "#f0f8fb", "#a9c1d0", "#254059"
SKY, GOLD, GRAY = "#68c7cc", "#ffd07f", "#8da9c9"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def timing(path, reference):
    rec = json.loads(gzip.decompress(path.read_bytes()))
    require(
        len(rec["stats"]) == 96
        and len(rec["summary"]) == 8
        and all(r["field"] == reference["multi"]["sha256"] for r in rec["summary"]),
        "repeated field digest",
    )
    times = [[], []]
    for i, expected in enumerate([False, True, True, False, True, False, False, True]):
        rows = [rank["iteration"][i] for rank in rec["stats"]]
        require(
            all(
                int(r["rank"]) == k
                and r["overlap"] == str(expected).lower()
                and int(r["index"]) == i
                for k, r in enumerate(rows)
            ),
            "schedule",
        )
        times[int(expected)].append(max(float(r["total"]) for r in rows))
    a, b = map(statistics.median, times)
    print(rec["job"], a, b, 1 - b / a)
    return times


def axes(fig, i, title, unit):
    ax = fig.add_axes([0.065 + 0.328 * i, 0.265, 0.255, 0.45], facecolor=BG)
    ax.set_title(title, loc="left", pad=38, size=15, color=WHITE, weight="bold")
    ax.text(0, 1.065, unit, transform=ax.transAxes, color=PALE, size=11)
    ax.tick_params(colors=PALE, labelsize=10, length=0, pad=7)
    ax.set_axisbelow(True)
    ax.grid(which="major", axis="y", color=GRID, lw=0.8)
    for spine in ax.spines.values():
        spine.set_visible(False)
    return ax


def logarithmic(ax, ticks, low, high):
    ax.set_yscale("log")
    ax.set_ylim(low, high)
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, pos: f"{x:g}%"))
    ax.yaxis.set_minor_locator(NullLocator())


def main(destination):
    directory = DATA / "691690a5be"
    report = json.loads((directory / "report.json").read_bytes())
    raw = (directory / "clouds.csv").read_bytes()
    require(
        hashlib.sha256(raw).hexdigest() == report["static"]["clouds"]["table_sha256"],
        "force ladder",
    )
    cloud = list(csv.DictReader(raw.decode().splitlines()))
    fig = plt.figure(figsize=(14.5, 6.1), facecolor=BG)
    fig.text(
        0.04, 0.92, "Periodic gravity in three dimensions", size=21, color=WHITE, weight="bold"
    )
    fig.text(
        0.04,
        0.861,
        "Force accuracy and particle clocks on REANA    /    Parallel timings on nnew001 and nnew002",
        color=PALE,
        size=12,
    )
    ax = axes(fig, 0, "Octree opening", "Total acceleration error vs. direct split")
    logarithmic(ax, [0.01, 0.1, 1, 5], 0.003, 7)
    for j, (color, label) in enumerate([(GOLD, "Monopole"), (SKY, "Quadrupole")]):
        values = [float(r["combined_error"]) * 100 for r in cloud[j * 4 : j * 4 + 4]]
        ax.plot(range(4), values, marker=["s", "o"][j], c=color, lw=2, label=label)
    ax.set_xticks(range(4), ["0.7", "0.5", "0.3", "0.15"])
    ax.set_xlabel("Opening θ", labelpad=8, color=PALE)
    ax.legend(loc="lower left", frameon=False, labelcolor=WHITE, fontsize=10)
    ax = axes(fig, 1, "Individual timesteps", "Momentum error vs. 122 global steps")
    logarithmic(ax, [0.002, 0.005, 0.01, 0.02, 0.04], 0.00145, 0.055)
    for names, color, label, style in [
        (["quad", "quad-scaled", "quad-quarter"], SKY, "θ = 0.3", "o-"),
        (["buckets", "bucket-scaled", "bucket-quarter"], GRAY, "Direct split", "s--"),
        (["quad", "half"], GOLD, "Only cap halved", "^-"),
    ]:
        values = [100 * report["clocks"][k]["comparisons"]["finer"]["momentum_l2"] for k in names]
        ax.plot(range(len(names)), values, style, c=color, lw=2, label=label)
    ax.set_xticks(range(3), ["4", "8", "16"])
    ax.set_xlabel("Coarse steps", labelpad=8, color=PALE)
    ax.legend(loc="lower left", frameon=False, labelcolor=WHITE, fontsize=9.5)
    ax = axes(fig, 2, "96-rank force time", "Seconds per evaluation, including output")
    reference = json.loads((DATA / "65e260a4fe/64.json").read_bytes())
    pairs = [
        timing(DATA / name, reference)
        for name in ["042b43b51e/paired-1689.json.gz", "3884ed1340/confirm-1691.json.gz"]
    ]
    ax.set_xlim(-0.48, 1.48)
    ax.set_ylim(0, 2.4)
    for i, color in enumerate((GRAY, SKY)):
        med = statistics.median(pairs[1][i])
        ax.bar(i, med, width=0.51, color=color, alpha=0.21)
        ax.hlines(med, i - 0.25, i + 0.25, colors=color, lw=2)
        ax.scatter(
            i + np.linspace(-0.15, 0.15, 4),
            pairs[1][i],
            s=32,
            color=color,
            edgecolor=BG,
            lw=0.5,
            zorder=3,
        )
        ax.text(i, 0.2, f"{med:.2f} s", color=WHITE, size=13, weight="bold", ha="center")
    ax.set_xticks([0, 1], ["PM after sum", "PM overlaps tree"])
    ax.set_xlabel("Four runs per schedule", labelpad=8, color=PALE)
    fig.text(
        0.04,
        0.063,
        "Separate checks    /    4,096 clustered particles    /    576 particles on mixed clocks    /    64³ static particles with a 128³ PM grid",
        color=PALE,
        size=11,
    )
    fig.savefig(destination, dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
