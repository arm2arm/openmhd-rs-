#!/usr/bin/env python3
"""Compare the weak transverse field across grids and with the half-step controls."""
from pathlib import Path
import sys

from plot import plt, HERE, RUST, TEAL, BLUE, INK
from refinement import GRIDS, ROOT, load


def plot(path):
    data = load(ROOT)
    plt.rcParams.update({
        "font.size": 10.5, "axes.labelcolor": INK, "text.color": INK,
        "axes.spines.right": False, "axes.spines.top": False, "axes.edgecolor": "#a7bdc8",
        "xtick.color": "#365266", "ytick.color": "#365266", "axes.titleweight": "bold",
        "axes.titlesize": 11.6, "axes.titlepad": 11, "axes.formatter.useoffset": False,
        "legend.frameon": False, "legend.fontsize": 9.5,
    })
    fig, (left, right) = plt.subplots(1, 2, figsize=(10.5, 3.95))
    fig.subplots_adjust(left=.085, bottom=.17, right=.985, top=.87, wspace=.28)
    for ax, title in zip((left, right), ["A    Magnetic response with cooling", "B    Final magnetic energy"]):
        ax.set_title(title, loc="left")
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dce5eb", lw=.65)
        ax.set_ylabel(r"$10^7\,\langle B_x^2+B_y^2\rangle/2$")
    for n, colour, marker in zip(GRIDS, ["#9f5823", "#bb8544", "#879147", TEAL, BLUE],
                                  ["v", "D", "s", "^", "o"]):
        rows = data["cooled", n]
        left.plot([r["time"] for r in rows], [r["transverse"]*1e7 for r in rows], color=colour,
                  label=f"{n} planes", marker=marker, ms=4.4, mfc="white", lw=1.6)
    left.set(xlabel=r"Time $\Omega t$", xticks=[0, .25, .5, .75, 1], xlim=(-.035, 1.035))
    left.legend(loc="upper left", ncol=2, labelspacing=.24, columnspacing=.7, handlelength=1.6)
    for i, (mode, label, colour, marker) in enumerate([("cooled", r"$\beta=10$", RUST, "o"),
                                                       ("adiabatic", "No cooling", TEAL, "s")]):
        values = [data[mode, n][-1]["transverse"]*1e7 for n in GRIDS]
        right.plot(GRIDS, values, color=colour, label=label, marker=marker, lw=1.5,
                   ms=6 if i == 0 else 4, mfc="white", ls="-" if i == 0 else "--")
        right.scatter(96, data[mode+"-half", 96][-1]["transverse"]*1e7, marker="o",
                      edgecolors=colour, facecolors="none", s=140 if i == 0 else 105, zorder=4,
                      label="Half steps" if i == 0 else None)
    right.set(xlabel="Vertical planes", xlim=(19, 149), xticks=GRIDS)
    right.legend(loc="lower right", labelspacing=.4)
    fig.savefig(path, dpi=175, metadata={"CreationDate": None} if path.suffix == ".pdf"
                else {"Software": "OpenMHD-RS"})
    plt.close(fig)


if __name__ == "__main__":
    plot(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "refinement.png")
