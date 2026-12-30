"""Draw the pressure-rule comparison from measured trajectory summaries."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

BLUE, RED, TEAL, GOLD = "#184e8e", "#b74422", "#007666", "#a0741d"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
TICKS = (11, 12, 13)


def chart(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, grid = plt.subplots(2, 2, figsize=(12, 8.6))
    fig.subplots_adjust(left=.085, right=.965, bottom=.155, top=.818, wspace=.23, hspace=.82)
    fig.text(.046, .94, "Magnetic jumps selected by local pressure contrast",
             weight="bold", fontsize=18)
    fig.text(.046, .891, "One tick spans 1/1024 of a crossing. Each trajectory advances its own gas and field together.",
             fontsize=10.6, color=TEXT)
    titles = ["Axial separation, N = 32 minus N = 16", "Local faces at the opening of tick 11",
              "Loss and translation at tick 13", "RMS divergence at tick 13"]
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
    for name, label, colour, marker in (("drift", "Drift", GOLD, "^"),
                                        ("local", "Local", BLUE, "o"),
                                        ("rim", "Rim", TEAL, "D"),
                                        ("pressure", "Pressure", RED, "s")):
        v = report["series"][name]
        a.plot(TICKS, [x*1e6 for x in v["axial"]], label=label, color=colour, marker=marker,
               lw=2, markeredgecolor="white", markeredgewidth=.7, ms=7)
    for i, n in enumerate((16, 32)):
        data = report["grids"][str(n)]
        first = data["openings"][0]
        both = first["both"]
        groups = [both, first["selected"]-both, first["geometric"]-both]
        overlap = [100*x/(6*n**3) for x in groups]
        values = data["windows"]["13"]["metrics"]
        p, ref = values["pressure"], values["local"]
        error = [100*((1-p["energy"])/(1-ref["energy"])-1),
                 100*(p["translation"]/ref["translation"]-1)]
        div = [100*(x/y-1) for x, y in zip(p["divergence_rms"], ref["divergence_rms"])]
        for ax, vals, labels in ((b, overlap, ["Both rules", "Pressure only", "Rim only"]),
                                  (c, error, ["Magnetic energy loss", "Translation error"]),
                                  (d, div, ["Linear LS", "Arithmetic", "Limited"])):
            ax.bar([k+.35*(i-.5) for k in range(len(vals))], vals, color=(BLUE, TEAL)[i],
                   width=.31, label=f"N = {n}")
            ax.set_xticks(range(len(vals)), labels)
    b.set_ylabel("Share of all faces (%)")
    for ax in (c, d):
        ax.set_ylabel("Change vs. Local (%)")
    for ax in grid.flat:
        ax.legend(loc="upper center", bbox_to_anchor=(.5, -.14), ncol=4, frameon=False,
                  fontsize=9.4, handlelength=1.6, columnspacing=1.2)
    fig.text(.046, .033, "Bottom panels compare pressure selection with Local on all faces. Positive values indicate larger errors.",
             color=TEXT, fontsize=9.3)
    fig.savefig(output, dpi=165)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    args = parser.parse_args()
    chart(json.loads(Path(__file__).with_name("report.json").read_bytes()), args.output)
