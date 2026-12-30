"""Show two-spacing cell errors alongside the legacy instantaneous flux score."""
import argparse
from pathlib import Path
from statistics import mean

from compare import METHODS, pick, verify
from plot import BLUE, GREY, GRID, INK, TEAL, VIOLET, Patch, plt

COLORS = (BLUE, VIOLET, TEAL)
LABELS = ("Native", "Unchanged tracked", "Live split")
PANELS = (
    ("pressure_mae", "Pressure MAE (%)", 100.),
    ("density_mae", "Density MAE (%)", 100.),
    ("entropy_mae", "Log entropy MAE", 1.),
    ("absolute", "Wide window   /   Absolute mass discrepancy", 1.),
)


def figure(data):
    fig, grid = plt.subplots(2, 2, figsize=(11.8, 9.5))
    fig.subplots_adjust(left=.095, right=.965, top=.765, bottom=.155, wspace=.225, hspace=.45)
    fig.text(.05, .94, "Live gas states at two shock spacings", size=21, weight="bold")
    fig.text(.05, .893, "Quiet mesh   •   128 central labels   •   Points mark the mean and whiskers span three tiles",
             size=11.8, color=GREY)
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(COLORS, LABELS)],
               loc="upper left", ncol=3, bbox_to_anchor=(.04, .873), frameon=False)
    for panel, (metric, heading, scale) in zip(grid.flat, PANELS):
        panel.spines[:].set_visible(False)
        panel.set_axisbelow(True)
        panel.grid(axis="y", color=GRID)
        panel.tick_params(length=0, pad=5, which="both")
        panel.set_title(heading, loc="left", size=13, weight="bold", pad=10)
        panel.set_yscale("log")
        panel.margins(y=.18)
        if metric == "absolute":
            sample = pick(data["windows"], window="wide", zone="all")
            panel.set_xticks([1, 2], ["Area", "Margin"])
            panel.set_xlim(.5, 2.5)
            marks = []
        else:
            sample = pick(data["endpoints"], group="central")
            panel.set_xticks([0, 1, 2], ["Native", "Area", "Margin"])
            panel.set_xlim(-.35, 2.43)
            marks = [("native", 0, BLUE)]
        for x, method in enumerate(METHODS, 1):
            marks.extend([(method, x-.19, VIOLET), (method+"-split", x+.19, TEAL)])
        for mode, x, color in marks:
            values = [scale*q[metric] for q in pick(sample, method=mode)]
            y = mean(values)
            panel.plot([x, x], [min(values), max(values)], marker="_", color=INK, lw=1.5)
            panel.plot(x, y, marker="o", ms=8, color=color)
            panel.annotate(f"{y:.3g}", (x, max(values)), xytext=(0, 8),
                           textcoords="offset points", ha="center", color=color, size=10)
    fig.text(.05, .072, "All vertical axes are logarithmic. The first three panels compare cell averages at the first accepted step past two spacings.",
             color=GREY, size=10)
    fig.text(.05, .042, "The last compares endpoint fluxes with instantaneous references at 0.30–0.65 spacings, in units of 128 h³ at unit density.",
             color=GREY, size=10)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"two.png", dpi=165)
