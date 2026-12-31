"""Show the paired changes over matched physical windows from report.json."""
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
BANDS = ("axis", "interior", "rim", "exterior")


def marker(color, name, shape):
    return Line2D([], [], color=color, marker=shape, ls="", label=name)


def contributions(ax, terms, net, labels):
    for i, d in enumerate(terms):
        for offset, (key, _, color) in zip((-.17, .17), labels):
            value = d[key]*1e6
            ax.bar(i+offset, value, color=color, width=.31, zorder=3)
            if net == "total":
                ax.annotate(f"{value:+.3f}", (i+offset, value), xytext=(0, 6 if value > 0 else -13),
                            textcoords="offset points", ha="center",
                            color=color if value > 0 else "#914f00", fontsize=9, weight="bold")
        ax.scatter(i, 1e6*d[net], s=46, color=INK, marker="D", linewidth=.7,
                   edgecolor="white", zorder=5)
    keys = [Patch(color=color, label=label) for _, label, color in labels]
    ax.legend(handles=[*keys, marker(INK, "Net", "D")],
              loc="upper center", bbox_to_anchor=(.5, -.155), ncol=3, frameon=False, fontsize=9)


def plot(report, output):
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 2, figsize=(11.8, 8.6))
    fig.subplots_adjust(left=.075, right=.965, bottom=.173, top=.827, wspace=.23, hspace=.79)
    fig.text(.046, .94, "The first reversal in Local's axial ordering", weight="bold", fontsize=18)
    fig.text(.046, .891, "N = 32 minus N = 16 in millionths of the axial ratio. Each tick spans 1/1024 of a crossing.",
             fontsize=10.6, color=TEXT)
    titles = ["Local separation through each change", "Change over ticks 11–12 by face rule",
              "Local contributions over ticks 11–12", "Effect of switching Local to Drift over ticks 11–12"]
    for i, (ax, title) in enumerate(zip(panels.flat, titles)):
        ax.set_title(title, fontsize=11.2, weight="bold", loc="left", pad=10)
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0, pad=5)
        ax.set_axisbelow(True)
        ax.yaxis.set_major_locator(MaxNLocator(nbins=5))
        ax.grid(axis="y", color=GRID, lw=.9)
        ax.axhline(0, color=TEXT, lw=.9)
        ax.margins(y=.17)
        if i % 2:
            ax.set_xlim(-.48, 2.48)
            ax.set_xticks(range(3), ["Drift", "Local", "Jump"])
    (a, b), (c, d) = panels
    a.set_xticks(range(4), ["Start", "+ Face", "+ Projection", "End"])
    for row, color in zip(report["windows"], (TEAL, RED, BLUE)):
        start = row["start_tick"]
        x = row["native"]["local"]["axial"]
        values = [1e6*x[k] for k in ("start", "after_face", "after_projection", "end")]
        a.plot(range(4), values, color=color, lw=2, marker="o", ms=5, label=f"{start}–{start+1}")
    a.legend(loc="upper center", bbox_to_anchor=(.5, -.155), ncol=3, frameon=False, fontsize=9)
    mid = report["windows"][1]
    for i, name in enumerate(NAMES):
        for state, color, shift in (("l", RED, -.19), ("d", BLUE, .19)):
            y = [1e6*mid["pairs"][state+p][name]["axial"]["net"] for p in "ld"]
            x = [i+shift+offset for offset in (-.09, .09)]
            b.plot(x, y, color=color, lw=2.2)
            for x0, y0, shape in zip(x, y, ("o", "D")):
                b.scatter(x0, y0, marker=shape, s=51, color=color, edgecolor="white", lw=.9, zorder=5)
    state_keys = [Line2D([], [], color=color, lw=2, label=label+" state")
                  for color, label in ((RED, "Local"), (BLUE, "Drift"))]
    b.legend(handles=[state_keys[0], marker(TEXT, "Local predictor", "o"),
                      state_keys[1], marker(TEXT, "Drift predictor", "D")],
             frameon=False, loc="upper center", ncol=2, bbox_to_anchor=(.5, -.155), fontsize=9)
    c.set_xticks(range(4), [key.title() for key in BANDS])
    contributions(c, [mid["native"]["local"][k] for k in BANDS], "native_net",
                  [("face", "Face target", TEAL), ("projection", "Projection", GOLD)])
    contributions(d, [mid["effects"][name]["net"] for name in NAMES], "total",
                  [("incoming", "Incoming state", TEAL), ("predictor", "Predictor", GOLD)])
    fig.text(.046, .044, "Each window combines one coarse step and two fine steps. Net changes include residual screening.",
             color=TEXT, fontsize=9.6)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    plot(json.loads((HERE / "report.json").read_bytes()), parser.parse_args().output)
