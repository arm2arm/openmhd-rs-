"""One measured wall time and received payload per CPU layout in job 1682."""

import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from review import CLUSTER, coupled, read


def main(output):
    baseline = read(CLUSTER / "gas-1680.json")
    sweep = read(CLUSTER / "gas-1682.json")
    coupled(baseline, baseline, False)
    coupled(baseline, sweep, True)
    cases = sweep["runs"]
    ranks = [v["ranks"] for v in cases]
    labels = [f"{v['ranks']} × {v['threads']}" for v in cases]
    elapsed = np.array([v["wall"] for v in cases])
    best = np.argmin(elapsed)
    received = np.array([v["bytes"] / 2**30 for v in cases])
    bg, white, muted, grid = "#071421", "#f0f8fb", "#a9c1d0", "#254059"
    sky, gold = "#68c7cc", "#ffd07f"
    colors = [gold if i == best else sky if r > 1 else "#8da9c9" for i, r in enumerate(ranks)]
    fig = plt.figure(figsize=(12, 7.15), facecolor=bg)
    fig.text(
        0.05, 0.92, "How the 64² gas run scales on Newton", color=white, size=21, weight="bold"
    )
    fig.text(
        0.05,
        0.862,
        "982 steps    /    73 identical snapshots    /    One timing per layout, including launch and output",
        color=muted,
        size=12,
    )
    y = np.arange(len(cases), dtype=float)
    y[3:] += 0.55
    fig.text(0.05, 0.782, "Ranks × threads", color=white, size=11, weight="bold")
    for j, (left, width, data, ticks, bound, title) in enumerate(
        [
            (0.185, 0.347, elapsed, [0, 50, 100, 150, 200], 225, "Elapsed time  (s)"),
            (0.602, 0.35, received, [0, 100, 200, 300], 350, "Total data received  (GiB)"),
        ]
    ):
        ax = fig.add_axes([left, 0.166, width, 0.59], facecolor=bg)
        ax.set_ylim(y[-1] + 0.55, -0.62)
        ax.set_xlim(0, bound)
        ax.set_yticks(y, labels if j == 0 else [""] * len(y))
        ax.set_xticks(ticks)
        ax.set_axisbelow(True)
        ax.grid(axis="x", c=grid, lw=0.7)
        ax.axhline(2.77, lw=0.85, c=grid)
        ax.tick_params(colors=muted, length=0, labelsize=11, pad=8)
        ax.set_title(title, pad=13, loc="left", weight="bold", size=12, color=white)
        ax.barh(y, data, height=0.48, color=colors)
        for i, v in enumerate(data):
            if j and ranks[i] == 1:
                ax.text(4, y[i], "one rank", va="center", color=muted, size=10)
            else:
                ax.text(
                    v + bound * 0.017,
                    y[i],
                    f"{v:.1f}",
                    va="center",
                    color=gold if i == best else white,
                    size=11,
                )
        for edge in ax.spines.values():
            edge.set_visible(False)
        if j == 0:
            ax.get_yticklabels()[best].set_color(gold)
    fig.text(
        0.05,
        0.055,
        "Top three runs used one node. The other seven used all 96 cores across two nodes.",
        color=muted,
        size=11,
    )
    fig.text(
        0.95,
        0.055,
        f"Single-core reference   {baseline['runs'][0]['wall']:.1f} s",
        color=white,
        size=11,
        ha="right",
    )
    fig.savefig(output, dpi=165)
    plt.close(fig)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
