"""Show entropy at each accepted step and pressure and density at interval end."""
import argparse
from pathlib import Path

from assess import METHODS, SEED, verify
from plot import BLUE, GREY, GRID, TEAL, VIOLET, Patch, pick, plt

COLORS = (BLUE, VIOLET, TEAL)
NAMES = ("Native", "Unchanged tracked", "Live split")


def figure(data):
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 9.4), sharey="col")
    fig.subplots_adjust(left=.1, right=.972, top=.775, bottom=.145, wspace=.23, hspace=.45)
    fig.text(.05, .94, "Live shock feedback over one outer interval", size=20, weight="bold")
    fig.text(.05, .895, f"Quiet seed {SEED}   •   128 central labels   •   Errors against the exact averages on each moving cell",
             size=11.6, color=GREY)
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(COLORS, NAMES)],
               loc="upper left", ncol=3, bbox_to_anchor=(.04, .873), frameon=False)
    for i, method in enumerate(METHODS):
        history, end = axes[i]
        for panel, title in zip((history, end), ("Log entropy MAE", "Final error (%)")):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5, which="both")
            panel.set_yscale("log")
            panel.set_title(method.title()+"   /   "+title, loc="left", size=13, weight="bold", pad=10)
        history.set_ylim(3e-5, .24)
        end.set_ylim(.003, 30.)
        end.set_xticks([0., 1.], ["Pressure MAE", "Density MAE"])
        end.set_xlim(-.48, 1.48)
        if i == 1:
            history.set_xlabel("Shock travel in initial cell spacings", color=GREY, labelpad=6)
        for j, mode in enumerate(("native", method, method+"-split")):
            rows = pick(data["steps"], mode=mode)
            history.plot([q["travel"] for q in rows], [q["central_entropy"] for q in rows],
                         color=COLORS[j], marker=("s", "o", "D")[j], markersize=5, lw=2)
            result, = pick(data["endpoints"], mode=mode, event="LAST", group="central")
            for k, key in enumerate(("pressure_mae", "density_mae")):
                x = k+(j-1)*.24
                y = 100.*result[key]
                end.plot(x, y, marker="o", ms=8, color=COLORS[j])
                end.annotate(f"{y:.3g}", (x, y), xytext=(0, 9),
                             textcoords="offset points", ha="center", color=COLORS[j], size=10)
    fig.text(.05, .056, "All vertical axes use logarithmic scales. Each run selects its own gas steps and finishes at the same outer time.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"feedback.png", dpi=165)
