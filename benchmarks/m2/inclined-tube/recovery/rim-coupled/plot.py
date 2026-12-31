"""Plot the measured coupled responses, including the no-feedback comparison."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

BLUE, RED, TEAL = "#165494", "#ae422a", "#047565"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
TICKS = (11, 12, 13)


def chart(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, grid = plt.subplots(2, 2, figsize=(11.6, 8.6))
    fig.subplots_adjust(left=.085, right=.965, bottom=.155, top=.818, wspace=.23, hspace=.82)
    fig.text(.046, .94, "Magnetic jumps on the rim with gas feedback", weight="bold", fontsize=18)
    fig.text(.046, .891, "One tick spans 1/1024 of a crossing. Each trajectory advances its own gas and field together.",
             fontsize=10.6, color=TEXT)
    titles = ["Axial separation, N = 32 minus N = 16", "Shift from the same rule on unchanged gas",
              "Magnetic energy loss relative to Local", "Limited-face RMS divergence relative to Local"]
    for ax, title in zip(grid.flat, titles):
        ax.set_title(title, fontsize=11, weight="bold", loc="left", pad=10)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.axhline(0, color=TEXT, lw=.9)
        ax.margins(y=.16)
    (a, b), (c, d) = grid
    a.set_xticks(TICKS)
    a.set_xlim(10.85, 13.15)
    a.set_ylabel("Millionths of initial RMS")
    scale = max(abs(v) for name in ("local", "rim") for v in report["series"][name]["feedback"])
    unit = next((p for p in (6, 9, 12, 15) if scale*10**p >= .5), 15)
    b.set_ylabel(f"Shift in separation × 10$^{{{unit}}}$")
    for name, label, colour, marker in (("drift", "Drift", RED, "^"),
                                        ("local", "Local", BLUE, "o"),
                                        ("rim", "Local on rim", TEAL, "D")):
        v = report["series"][name]
        a.plot(TICKS, [x*1e6 for x in v["axial"]], label=label, color=colour, marker=marker,
               lw=2, markeredgecolor="white", markeredgewidth=.7, ms=7)
        if name != "drift":
            b.plot(TICKS, [x*10**unit for x in v["feedback"]], label=label, color=colour,
                   marker=marker, lw=2, markeredgecolor="white", markeredgewidth=.7, ms=7)
    b.set_xticks(TICKS)
    b.set_xlim(10.85, 13.15)
    for i, n in enumerate((16, 32)):
        windows = report["grids"][str(n)]["windows"]
        loss, divergence = [], []
        for tick in (12, 13):
            values = windows[str(tick)]["metrics"]
            r, l = values["rim"], values["local"]
            loss.append(100*((1-r["energy"])/(1-l["energy"])-1))
            divergence.append(100*(r["divergence_rms"][2]/l["divergence_rms"][2]-1))
        for ax, vals in ((c, loss), (d, divergence)):
            ax.bar([k+.35*(i-.5) for k in (0, 1)], vals, color=(BLUE, TEAL)[i],
                   width=.31, label=f"N = {n}")
            ax.set_xticks([0, 1], ["Tick 12", "Tick 13"])
            ax.set_ylabel("Relative change (%)")
    for ax in grid.flat:
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.14), ncol=3, frameon=False,
                  fontsize=9.4, handlelength=1.6)
    fig.text(.046, .033, "Bottom panels compare Local on the rim with Local on all faces. A positive value means a larger error.",
             color=TEXT, fontsize=9.3)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    args = parser.parse_args()
    chart(json.loads(Path(__file__).with_name("report.json").read_bytes()), args.output)
