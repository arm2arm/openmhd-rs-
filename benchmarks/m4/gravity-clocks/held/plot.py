"""Draw the matched gas momentum comparison from the checked histories."""
from pathlib import Path
import math
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, LogFormatterMathtext, NullLocator

from study import LEVELS, SCHEMES, archive, screen, offset

INK = "#162e44"
MUTED = "#475f73"
ORIGINAL = "#a34f15"
HELD = "#006c68"


def plot(data):
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 12,
                         "text.color": INK, "axes.labelcolor": INK, "xtick.color": MUTED,
                         "ytick.color": MUTED, "mathtext.fontset": "dejavusans"})
    figure = plt.figure(figsize=(12, 6.4), facecolor="white")
    figure.text(.048, .925, "Gas momentum difference from uniform fine gravity",
                size=21, weight="bold")
    figure.text(.049, .862, "RMS per cell in code units   ·   27 moving cells and 64 particles   ·   "
                "Logarithmic vertical axes", size=12, color=MUTED)
    for i, (path, title, low) in enumerate((
        ("prefix", "Before contact   ·   fixed gas steps", -12),
        ("contact", "Through contact   ·   refined gas steps", -10),
    )):
        ax = figure.add_axes([.103+.482*i, .275, .372, .46])
        ax.set_title(title, fontsize=14, loc="left", fontweight="bold", color=INK, pad=14)
        ax.set_xlim(-.12, 2.87)
        ax.set_ylim(10.**low, 10.**(low+4))
        ax.set_yscale("log")
        ax.yaxis.set_major_locator(FixedLocator([10.**k for k in range(low, low+5)]))
        ax.yaxis.set_major_formatter(LogFormatterMathtext())
        ax.yaxis.set_minor_locator(NullLocator())
        ax.set_xticks(range(3))
        ax.set_xticklabels(LEVELS)
        ax.tick_params(which="both", length=0, pad=7)
        ax.set_axisbelow(True)
        ax.hlines([10.**k for k in range(low, low+5)], -.12, 2.035,
                  linewidth=.9, color="#dce4e9", zorder=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
        ax.set_xlabel("Blocks per " + ("H/8" if i == 0 else "H") +
                      ("   ·   t = H/4" if i == 0 else "   ·   t = 2H"), labelpad=9)
        for label, style, color in [("Original", "--s", ORIGINAL), ("Held", "-o", HELD)]:
            v = [offset(data, path, SCHEMES[label], n)[1] for n in LEVELS]
            if any(not (10.**low < x < 10.**(low+4)) for x in v):
                raise ValueError(f"{path} point outside figure")
            ax.plot(range(3), v, style, lw=2.6, color=color, ms=8, clip_on=False)
            ax.text(2.12, v[-1], label, ha="left", va="center", color=color, weight="bold")
        gain = screen(data)[path]["gains"][-1]
        y = math.sqrt(offset(data, path, "", 4)[1]*offset(data, path, "-held", 4)[1])
        ax.annotate("", xy=(2, offset(data, path, "-held", 4)[1]),
                    xytext=(2, offset(data, path, "", 4)[1]),
                    arrowprops=dict(arrowstyle="->", color=MUTED, lw=1.2, shrinkA=9, shrinkB=8))
        ax.text(2.12, y, f"{gain:.1f}×", weight="bold", ha="left", va="center", fontsize=13)

    figure.add_artist(plt.Line2D([.048, .952], [.132, .132], color="#bbcbd4", lw=1))
    figure.text(.049, .055, "ΔE at 2H, four blocks", weight="bold", fontsize=13)
    for x, label, color in [(0.307, "Original", ORIGINAL), (0.532, "Held", HELD), (0.716, "Fine", INK)]:
        value = data["contact"+SCHEMES[label], 4][1]["energy"]
        figure.text(x, .055, f"{label}  {value:+.5e}", color=color, fontsize=12)
    return figure


if __name__ == "__main__":
    plot(archive()).savefig(Path(__file__).with_name("momentum.png"), dpi=160,
                            metadata={"Software": "OpenMHD-RS"})
