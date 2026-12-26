#!/usr/bin/env python3
"""Plot the complete magnetic and nonmagnetic histories from the registered window."""
from pathlib import Path
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator
from matplotlib.lines import Line2D

from check import stats
from diagnostics import histories

HERE = Path(__file__).parent
CASES = {
    "m12s11": ("24² × 12, seed 11", "#087b75", "-", "o"),
    "m12s29": ("24² × 12, seed 29", "#087b75", (0, (4, 2)), "o"),
    "m16s11": ("32² × 16, seed 11", "#ad4930", "-", "s"),
    "m16s29": ("32² × 16, seed 29", "#ad4930", (0, (4, 2)), "s"),
    "h12s11": ("No field", "#777d91", (0, (1.5, 2)), "D"),
}


def draw(data, path):
    ink = "#152e41"
    plt.rcParams.update({
        "font.size": 11.5, "axes.labelcolor": ink, "text.color": ink,
        "axes.spines.right": False, "axes.spines.top": False, "axes.edgecolor": "#a7bdc8",
        "xtick.color": "#365266", "ytick.color": "#365266", "axes.titleweight": "bold",
        "axes.titlesize": 13, "axes.titlepad": 10, "font.family": "DejaVu Sans",
        "axes.formatter.useoffset": False,
    })
    fig, grid = plt.subplots(2, 2, figsize=(12, 8.15))
    fig.subplots_adjust(left=.085, bottom=.125, right=.973, top=.818, hspace=.45, wspace=.25)
    fig.text(.028, .948, "Magnetorotational instability in a cooling box", size=20, weight="bold")
    axes = list(grid.flat)
    titles = ["Magnetic energy in fluctuations", "Energy fraction in non-axisymmetric modes",
              "Mean gas pressure", "Ratio of mean stress to mean pressure"]
    for i, (ax, title) in enumerate(zip(axes, titles)):
        ax.set_title(title, loc="left")
        if i < 3:
            ax.set(xlim=(0, 60), xticks=range(0, 61, 10))
            for t in (20, 40):
                ax.axvspan(t, t+10, facecolor="#eaf1f5", edgecolor="none", zorder=0)
            ax.axvline(20, ls=":", lw=1.1, color="#607c8a", zorder=1)
        ax.grid(axis="y", color="#cedae2", alpha=.62, lw=.7)
        ax.set_axisbelow(True)

    handles = []
    for pos, (key, (name, colour, style, marker)) in enumerate(CASES.items()):
        rows = data[key]
        time = [r["time"] for r in rows]
        kw = dict(color=colour, ls=style, lw=1.75)
        handles.append(Line2D([], [], label=name, marker=marker, markersize=5,
                              markerfacecolor="white" if key.endswith("29") else colour, **kw))
        if key.startswith("m"):
            axes[0].plot(time, [r["energy"] for r in rows], **kw)
            axes[1].plot(time, [r["y_fraction"] for r in rows], **kw)
        axes[2].plot(time, [r["pressure"] for r in rows], **kw)
        # One point per complete block. Use a ratio of means throughout.
        blocks = [rows[start:start+40] for start in range(81, 241, 40)]
        x = [i + (pos-2)*.063 for i, block in enumerate(blocks) if len(block) == 40]
        y = [stats(block)[4] for block in blocks if len(block) == 40]
        fill = "white" if key.endswith("29") else colour
        axes[3].plot(x, y, marker=marker, markersize=6, markerfacecolor=fill, **kw)

    axes[0].set(yscale="log", ylim=(4e-5, 90), ylabel=r"$E / P_0$")
    axes[0].set_yticks([1e-4, 1e-2, 1, 10])
    axes[1].set(ylim=(-.02, 1.03))
    axes[1].yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    axes[2].set(yscale="log", ylabel=r"$P / P_0$", xlabel=r"Time $\Omega t$")
    axes[3].set(xticks=range(4), xticklabels=["20–30", "30–40", "40–50", "50–60"],
                xlabel=r"Time interval in $\Omega t$", xlim=(-.34, 3.34))
    axes[3].yaxis.set_major_locator(MaxNLocator(6))
    axes[3].yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    axes[3].axhline(0, color="#8ba1ac", lw=.9, zorder=1)
    fig.legend(handles=handles, loc="upper left", bbox_to_anchor=(.021, .925, .96, .01),
               ncol=5, frameon=False, handlelength=2.6, mode="expand", fontsize=11)
    fig.text(.028, .021, "The dotted vertical line marks the start of the four averaging intervals.  "
             "Shading alternates between intervals.", size=10.5, color="#405a6b")
    fig.savefig(path, dpi=165, facecolor="white", metadata={"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    version = sys.argv[1] if len(sys.argv) > 1 else "v4"
    if version not in ("v4", "v5", "v6", "v7") or len(sys.argv) > 2:
        sys.exit("use plot.py [v4|v5|v6|v7]")
    name = "transport.png" if version == "v4" else f"transport-{version}.png"
    draw(dict(histories(HERE / "rows" / version, True)), HERE / name)
