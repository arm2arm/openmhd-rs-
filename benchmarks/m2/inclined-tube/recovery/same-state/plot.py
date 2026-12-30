"""Show the paired changes printed by the common-state probe."""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import MaxNLocator

HERE = Path(__file__).resolve().parent
BLUE, RED, TEAL, GOLD = "#14518e", "#ae422a", "#047565", "#ba7618"
INK, TEXT, GRID = "#112f45", "#495e6d", "#dce6ea"
NAMES = ("drift", "local", "jump")


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 2, figsize=(11.8, 8.3), sharey="row")
    fig.subplots_adjust(left=.095, right=.965, bottom=.185, top=.806, hspace=.51, wspace=.105)
    fig.text(.044, .941, "Which induction changes can the curl represent?", fontsize=18, weight="bold")
    fig.text(.044, .894, "The three magnetic face rules share the same Local input, predictor and raw curl on each mesh.",
             fontsize=10.6, color=TEXT)
    for ax in panels.flat:
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.set_xlim(-.53, 2.53)
        ax.set_xticks(range(3), ["Drift", "Local", "Jump"])
    panels[0, 0].set_ylabel("Outside curl range (%)", labelpad=10)
    panels[1, 0].set_ylabel("Axial rate difference (×10⁻³)", labelpad=10)
    for col, (clock, label) in enumerate((("initial", "0"), ("endpoint", "1/16"))):
        a, b = panels[0, col], panels[1, col]
        a.set_title("Probe starting at t = "+label, fontsize=11.8, weight="bold", loc="left", pad=10)
        for key, shift, color in (("coarse", -.17, BLUE), ("fine", .17, RED)):
            rows = report[key][clock]["rules"]
            a.bar([i+shift for i in range(3)], [100*rows[k]["norms"]["fraction"] for k in NAMES],
                  width=.31, color=color)
        b.axhline(0, color=TEXT, lw=.9)
        data = report["fine_minus_coarse_rates"][clock]
        for key, shift, color in (("face", -.17, TEAL), ("projection", .17, GOLD)):
            b.bar([i+shift for i in range(3)], [1000*data[k]["axial"][key] for k in NAMES],
                  width=.31, color=color)
        b.scatter(range(3), [1000*data[k]["axial"]["net"] for k in NAMES],
                  color=INK, s=48, marker="D", linewidth=.7, edgecolor="white", zorder=5)
    fig.legend(handles=[Patch(color=BLUE, label="N = 16"), Patch(color=RED, label="N = 32")],
               frameon=False, loc="center", ncol=2, bbox_to_anchor=(.52, .497))
    fig.legend(handles=[Patch(color=TEAL, label="Face target"), Patch(color=GOLD, label="Curl projection"),
                        Line2D([], [], color=INK, marker="D", ls="", label="Net including screening")],
               frameon=False, loc="center", ncol=3, bbox_to_anchor=(.52, .11))
    fig.text(.044, .047, "Top panels show the fraction of the target increment in RMS norm. Bottom panels show fine minus coarse rates per crossing.",
             fontsize=9.6, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("output", type=Path)
    plot(json.loads((HERE / "report.json").read_bytes()), cli.parse_args().output)
