"""Plot measured step populations and radial mass profiles from audit.py."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, ScalarFormatter
import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("plot", type=Path)
    args = parser.parse_args()
    plt.rcParams.update({
        "font.size": 12, "text.color": "#17233b", "axes.labelcolor": "#364357",
        "xtick.color": "#364357", "ytick.color": "#364357", "axes.edgecolor": "#8f9aad",
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    })
    fig, axes = plt.subplots(2, 2, figsize=(13.8, 8.6))
    fig.subplots_adjust(left=.085, bottom=.095, top=.885, right=.97, hspace=.55, wspace=.23)
    fig.text(.085, .95, "Gas disk at higher resolution", fontsize=20, weight="bold")
    fig.text(.97, .95, "32,000 elements per method   /   288 Myr", ha="right", fontsize=14)

    def title(ax, text):
        ax.set_title(text, weight="bold", loc="left", fontsize=14, pad=12)
        ax.grid(axis="y", color="#e2e7ec")

    for ax, name, method in zip(axes[0], ("SPH particles", "Lloyd cells"), ("sph", "lloyd")):
        bins = np.genfromtxt(args.data/f"{method}-clocks.csv", delimiter=",", names=True)
        title(ax, f"Local timesteps of {name}")
        for level, color in enumerate(("#007c79", "#345fa9", "#943878", "#c67121",
                                       "#566273", "#29495c", "#8e6118")):
            values = bins[f"level{level}"]
            if np.any(values):
                times = .375*bins["window"]
                if values.max() < 32:
                    # Individual cells lie below the resolution of the percent axis.
                    mask = values > 0
                    peak = int(np.argmax(values))
                    ax.scatter(times[mask], values[mask]/32000, marker="D", s=32,
                               color=color, clip_on=False, zorder=4)
                    ax.annotate(f"{375/2**level:g} kyr in {mask.sum()} windows",
                                xy=(times[peak], values[peak]/32000), xytext=(times[peak]-34, .064),
                                fontsize=10.5, ha="center", color="#934606",
                                arrowprops=dict(arrowstyle="-", color=color, lw=1.2))
                else:
                    ax.plot(times, values/32000, lw=1.6, color=color,
                            label=f"{375/2**level:g} kyr")
        ax.set(xlim=(0, 288), xticks=np.arange(0, 289, 48), xlabel="Time (Myr)",
               ylim=(0, .56), yticks=np.arange(0, .51, .1))
        ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
        ax.legend(ncol=3, loc="upper center", frameon=False, handlelength=1.35, fontsize=11)
    profiles = np.genfromtxt(args.data/"profiles.csv", delimiter=",", names=True)
    radii = np.r_[profiles["r_in_kpc"], profiles["r_out_kpc"][-1]]
    for ax, time in zip(axes[1], (144, 288)):
        title(ax, f"Surface density at {time} Myr")
        for method, name, color in (("sph", "SPH", "#006f78"), ("lloyd", "Lloyd", "#bd481d")):
            ax.stairs(profiles[f"{method}_{time}"], radii, baseline=None, color=color,
                      label=name, lw=2.1, linestyle="--" if method == "lloyd" else "-")
        ax.set(yscale="log", xlim=(0, 14), ylim=(.1, 60), xticks=np.arange(0, 15, 2),
               yticks=[.1, .3, 1, 3, 10, 30], xlabel="Radius (kpc)", ylabel="Solar masses / pc²")
        ax.yaxis.set_major_formatter(ScalarFormatter())
        ax.legend(loc="upper right", frameon=False)
    fig.savefig(args.plot, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
