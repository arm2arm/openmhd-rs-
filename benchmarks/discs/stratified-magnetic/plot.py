#!/usr/bin/env python3
"""Regression figures from the archived histories and horizontal averages."""
import json
from pathlib import Path
import math
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter, MaxNLocator
import numpy as np

from check import ROOT, LADDER, read, require

HERE = Path(__file__).parent
INK = "#143449"
TEAL = "#00766a"
RUST = "#b34324"
BLUE = "#325891"


def plot(path):
    plt.rcParams.update({
        "font.size": 10.4, "axes.labelcolor": INK, "text.color": INK,
        "axes.spines.right": False, "axes.spines.top": False, "axes.edgecolor": "#a7bdc8",
        "xtick.color": "#365266", "ytick.color": "#365266", "axes.titleweight": "bold",
        "axes.titlesize": 11.6, "axes.titlepad": 11, "axes.formatter.useoffset": False,
        "legend.frameon": False, "legend.fontsize": 9.3,
    })
    figure, (left, mid, right) = plt.subplots(1, 3, figsize=(12.7, 4.0))
    figure.subplots_adjust(top=.87, bottom=.17, left=.064, right=.982, wspace=.37)
    for ax, title in zip((left, mid, right),
                         ("A   Vertical structure", "B   MRI growth error", "C   Cooling and compression")):
        ax.set_title(title, loc="left")
        ax.grid(axis="y", color="#cedae2", alpha=.67, lw=.7)
        ax.set_axisbelow(True)

    profiles = json.loads((ROOT / "profiles.json").read_text())
    z = np.linspace(-3, 3, 401)
    for case, col, label, colour, marker, exact in [
        ("toroidal", 1, "Gas, stellar gravity", BLUE, "o", np.exp(-z*z/2)),
        ("slab", 1, "Gas, self-gravity", RUST, "s", 1/np.cosh(z)**2),
        ("toroidal", 3, "Toroidal field", TEAL, "^", 0.3*np.cos(np.pi*z/6)),
    ]:
        name = f"{case}96.txt"
        state = (ROOT / "cases" / name).read_text().splitlines()[-2].split()[-1]
        require(profiles[case]["state_sha256"] == state, "different profile endpoint")
        rows = np.array(profiles[case]["planes"])
        left.plot(z, exact, lw=1.5, color=colour)
        left.plot(rows[1::4, 0], rows[1::4, col], marker=marker, ms=4, color=colour, mfc="white",
                  lw=0., label=label)
    left.set(xlabel="Height z", ylabel="Density or field in box units", xlim=(-3, 3), ylim=(-.025, 1.48),
             xticks=range(-3, 4), yticks=np.linspace(0, 1, 5))
    left.legend(loc="upper left", handletextpad=.25, labelspacing=.24)

    for n, colour, marker in zip(LADDER, [RUST, BLUE, TEAL], ["o", "s", "^"]):
        rows = read(ROOT / "cases" / f"channel{n}.txt", "channel", n)
        times = np.array([r["time"] for r in rows])
        amplitude = np.array([math.hypot(r["ux"], r["uy"]) for r in rows])
        error = amplitude / amplitude[0] * np.exp(-0.75*times) - 1
        mid.plot(times, error, lw=1.6, marker=marker, ms=4, mfc="white",
                 color=colour, label=f"{n} planes")
    mid.set(xlabel=r"Time $\Omega t$", ylabel="Relative velocity amplitude error",
            xticks=np.linspace(0, 2, 5), xlim=(-.035, 2.035))
    mid.yaxis.set_major_locator(MaxNLocator(6))
    mid.yaxis.set_major_formatter(PercentFormatter(1, decimals=2))
    mid.legend(loc="lower left", labelspacing=.33)

    for case, label, colour in [("cooled", r"$\beta=10$", RUST), ("adiabatic", "No cooling", TEAL)]:
        for n, style, marker in [(24, "--", "o"), (48, "-", "s")]:
            rows = read(ROOT / "cases" / f"{case}{n}.txt", case, n)
            right.plot([r["time"] for r in rows], [r["height"]/rows[0]["height"]-1 for r in rows],
                       color=colour, ls=style, lw=1.6, marker=marker, ms=4, mfc="white",
                       label=f"{label}, {n} planes")
    right.set(xlabel=r"Time $\Omega t$", ylabel="Change in RMS height",
              xticks=[0, .25, .5, .75, 1.], xlim=(-.02, 1.02))
    right.yaxis.set_major_locator(MaxNLocator(6))
    right.yaxis.set_major_formatter(PercentFormatter(1, decimals=1))
    right.legend(loc="lower left", labelspacing=.28)
    figure.savefig(path, dpi=175, metadata=({"CreationDate": None} if path.suffix == ".pdf"
                                           else {"Software": "OpenMHD-RS"}))
    plt.close(figure)


if __name__ == "__main__":
    plot(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "layer.png")
