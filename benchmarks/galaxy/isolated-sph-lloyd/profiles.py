"""Plot measured mass profiles and time histories from the archived reductions."""
import lzma
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = Path(__file__).resolve().parent


def steps(case):
    with lzma.open(HERE/"records"/f"{case}.csv.xz", "rt") as f:
        return np.genfromtxt((s for s in f if not s.startswith("rejected ")),
                             delimiter=",", names=True)


def main():
    profiles = np.genfromtxt(HERE/"profiles.csv", delimiter=",", names=True)
    colors = {"sph": "#006f78", "lloyd": "#b54220", "fluid": "#64469e"}
    names = {"sph": "SPH", "lloyd": "Lloyd", "fluid": "Uncorrected mesh"}
    plt.rcParams.update({"font.size": 11, "axes.spines.top": False, "axes.spines.right": False,
                         "axes.edgecolor": "#a5adb7", "text.color": "#172b40",
                         "axes.labelcolor": "#314659", "axes.titlecolor": "#172b40"})
    fig, (a, b, c) = plt.subplots(1, 3, figsize=(15, 4.65))
    fig.subplots_adjust(left=.06, right=.985, bottom=.18, top=.78, wspace=.34)
    for ax, title in zip((a, b, c), ("Gas at 144 Myr", "Generator offset", "Mass change by ID")):
        ax.set_title(title, fontsize=15, loc="left", pad=15, weight="bold")
        ax.grid(axis="y", color="#dde4ea", lw=.8)
        ax.set_axisbelow(True)
    r = (profiles["r_in_kpc"] + profiles["r_out_kpc"])/2
    for case in ("sph", "lloyd", "fluid"):
        data = steps(case)
        a.plot(r, profiles[case], marker="o", markersize=4, color=colors[case],
               label=names[case], lw=2)
        if case != "sph":
            b.plot(data["time"], data["offset"], lw=2.2, color=colors[case])
        c.plot(data["time"], 100*data["initial_change"], lw=2.2, color=colors[case])
    a.set(xlim=(0, 14), ylim=(0, 31), xlabel="Radius  (kpc)",
          ylabel="Surface density  (solar masses / pc²)")
    for ax in (b, c):
        ax.set(xlim=(0, 144), xticks=[0, 36, 72, 108, 144], xlabel="Time  (Myr)")
    b.set(ylabel="RMS distance / √area", ylim=(0, .23))
    c.set(ylabel="Half of the absolute changes / total  (%)", ylim=(-.45, 14.5))
    fig.legend(*a.get_legend_handles_labels(), loc="upper center", ncol=3, frameon=False,
               bbox_to_anchor=(.5, 1.005), fontsize=12)
    fig.savefig(HERE/"media/profiles.png", dpi=150)


if __name__ == "__main__":
    main()
