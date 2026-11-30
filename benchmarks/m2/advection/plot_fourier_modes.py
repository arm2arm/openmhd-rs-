"""Plot the complex Fourier response of the saved fixed-mesh crossings."""
import argparse
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle


def complex_response(record):
    modes = record["modes"]
    if len(modes) != 6:
        raise ValueError("expected six analytic modes in each measured crossing")
    return [
        (m["amplitude_ratio"] * math.cos(m["phase_radians"]),
         m["amplitude_ratio"] * math.sin(m["phase_radians"]))
        for m in modes
    ]


def plot(audit, point, output):
    source = json.loads(audit.read_bytes())["cases"]
    profiles = [
        ("Original", "#52657c", "o", "original"),
        ("Compact slope", "#178579", "^", "compact"),
        ("Quadratic face", "#bc751f", "s", "quadratic"),
        ("Compact upwind point", "#394da8", "D", None),
    ]
    results = json.loads(point.read_bytes())["reviewed"]
    data = {}
    for n in (8, 16):
        family = f"n{n}-fresh-a-fixed-zero"
        for label, _, _, key in profiles:
            record = (source[key + "/" + family]["spectral"] if key is not None else
                      results[family]["report"]["candidate"]["spectral"])
            data[(n, label)] = complex_response(record)
    points = [p for values in data.values() for p in values]
    ymax = max(.38, math.ceil(10 * max(abs(y) for _, y in points)) / 10 + .05)
    xmax = max(1.12, max(x for x, _ in points) + .08)
    xmin = min(-.025, min(x for x, _ in points) - .03)

    fig, axes = plt.subplots(1, 2, figsize=(9.4, 4.65), sharey=True)
    fig.subplots_adjust(left=.095, right=.975, top=.78, bottom=.235, wspace=.14)
    fig.suptitle("One-box transport changes amplitude and phase", x=.095, ha="left",
                 y=.965, fontsize=16, fontweight="bold", color="#17283a")
    fig.text(.095, .883, "Six vector-potential modes on the fixed jittered grid",
             fontsize=10.5, color="#52657c")
    for ax, n in zip(axes, (8, 16)):
        for radius in (.25, .5, .75, 1.):
            ax.add_patch(Circle((0, 0), radius, fill=False, edgecolor="#d8e0e8",
                                linewidth=.8, linestyle="dashed", zorder=0))
        ax.axhline(0, color="#aebcca", lw=.8, zorder=0)
        for label, color, marker, _ in profiles:
            ax.scatter(*zip(*data[(n, label)]), s=40, marker=marker, color=color,
                       edgecolor="white", linewidth=.5, label=label, zorder=2)
        ax.scatter(1, 0, marker="+", color="#142336", linewidth=1.5, s=80, label="Analytic", zorder=3)
        ax.set(xlim=(xmin, xmax), ylim=(-ymax, ymax), xlabel="Real part", aspect="equal")
        ax.set_title(f"{n}³ cells", loc="left", fontweight="bold", pad=9)
        ax.spines[["top", "right"]].set_visible(False)
        ax.spines[["bottom", "left"]].set_color("#aebcca")
    axes[0].set_ylabel("Imaginary part")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(.53, .025),
               frameon=False, ncol=3, fontsize=9)
    fig.savefig(output, dpi=200, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint_audit", type=Path)
    parser.add_argument("point_comparison", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot(args.endpoint_audit, args.point_comparison, args.output)
