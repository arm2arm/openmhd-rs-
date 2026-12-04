"""Plot the independently reviewed characteristic F02 refinement measurements."""
import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, FuncFormatter, NullLocator


def render(report, output):
    results = json.loads(report.read_bytes())["ladders"]["results"]
    levels = (8, 16, 32)
    series = (
        ("fixed-sphere", "Fixed", "#275b97", "o"),
        ("comoving-sphere", "Comoving", "#9d3e2f", "s"),
        ("deforming-sphere", "Prescribed shear", "#007f72", "^"),
        ("deforming-tube-z", "Prescribed shear", "#007f72", "^"),
    )
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.0), gridspec_kw={"width_ratios": [1.32, 1]})
    fig.subplots_adjust(left=0.105, right=0.97, top=0.73, bottom=0.18, wspace=0.28)
    fig.suptitle("Compact magnetic fields after one box crossing",
                 x=0.105, y=0.96, ha="left", fontsize=17, weight="bold")
    fig.text(0.105, 0.855, "Original jitter seed · periodic characteristic transport · independently reviewed",
             fontsize=10, color="#435361")

    for (key, label, color, marker), ax in zip(series, (axes[0], axes[0], axes[0], axes[1])):
        result = results[key]["result"]
        if result["complete"] is not True:
            raise ValueError(f"incomplete refinement {key}")
        bounds = result["magnetic_l1"]
        lows, highs = [lo * 1e6 for lo, _ in bounds], [hi * 1e6 for _, hi in bounds]
        midpoints = [(lo + hi) / 2 for lo, hi in zip(lows, highs)]
        if key.endswith("sphere"):
            label += f"  {result['trend']['order_interval'][0]:.2f}"
        ax.plot(levels, midpoints, color=color, marker=marker, markersize=6,
                markerfacecolor="white", markeredgewidth=1.5, linewidth=1.7, label=label)
        ax.fill_between(levels, lows, highs, color=color, alpha=0.18)
    limit = results["deforming-sphere"]["result"]["magnetic_l1"][0][0] * 1e6
    axes[0].plot(levels, [limit * (8 / n) ** 1.8 for n in levels], "--", color="#6d7480",
                 linewidth=1.1, label="Required order 1.80")
    axes[0].set_ylabel(r"Volume-weighted magnetic $L_1$ ($10^{-6}$ code units)")
    axes[0].set_title("Smooth sphere", loc="left", fontsize=12, weight="bold")
    axes[1].set_title(r"Axial tube $z$", loc="left", fontsize=12, weight="bold")
    for ax, ticks in zip(axes, ((1, 3, 10, 30, 100), (10, 20, 30, 50))):
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xlim(7.5, 34)
        ax.set_xticks(levels, ["8³", "16³", "32³"])
        ax.xaxis.set_minor_locator(NullLocator())
        ax.yaxis.set_major_locator(FixedLocator(ticks))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_ylim(ticks[0] * 0.82, ticks[-1] * 1.18)
        ax.set_xlabel("Mesh generators")
        ax.grid(axis="y", color="#dce3e7")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].legend(loc="upper right", fontsize=8.5, frameon=False)
    axes[1].text(0.96, 0.92, "Strict decrease required", transform=axes[1].transAxes,
                 ha="right", fontsize=8.5, color="#435361")
    fig.savefig(output, dpi=185, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    render(args.report, args.output)
