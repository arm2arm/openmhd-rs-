"""Show the moving-face quadrature comparisons on identical gas histories."""
import argparse
from pathlib import Path
from statistics import mean

from moving import METHODS, RULES, pick, verify
from plot import BLUE, GREY, GRID, INK, TEAL, VIOLET, Patch, plt

COLORS = (BLUE, VIOLET, TEAL)
PANELS = (
    ("terms", "pressure_mae", "Full integration", "Thermal MAE (%)", 100.),
    ("work", None, "Mechanical work", "Absolute error per 512 h³", 1.),
    ("endpoints", "pressure_mae", "Projected pressure", "Pressure MAE (%)", 100.),
    ("endpoints", "entropy_mae", "Projected log entropy", "Log entropy MAE", 1.),
)


def figure(data):
    fig, grid = plt.subplots(2, 2, figsize=(11.4, 9.5))
    fig.subplots_adjust(left=.125, right=.965, top=.775, bottom=.144, wspace=.34, hspace=.45)
    fig.text(.05, .94, "Quadrature on moving Voronoi faces", size=21, weight="bold")
    fig.text(.05, .895, "Quiet mesh   •   Three tiles per model   •   Points show means and whiskers show the tile range",
             size=11.6, color=GREY)
    names = ("Unchanged", "Whole step", "Split at crossings")
    fig.legend(handles=[Patch(color=c, label=s) for c, s in zip(COLORS, names)],
               loc="upper left", ncol=3, bbox_to_anchor=(.04, .872), frameon=False)
    for panel, (table, key, heading, unit, scale) in zip(grid.flat, PANELS):
        panel.spines[:].set_visible(False)
        panel.set_axisbelow(True)
        panel.grid(axis="y", color=GRID)
        panel.tick_params(length=0, pad=5, which="both")
        panel.set_title(heading, loc="left", size=13, weight="bold", pad=10)
        panel.set_ylabel(unit, color=GREY, labelpad=8)
        panel.set_xticks(range(len(METHODS)), [m.title() for m in METHODS])
        panel.set_xlim(-.48, 1.48)
        panel.set_yscale("log")
        panel.margins(y=.16)
        for i, method in enumerate(METHODS):
            rows = pick(data[table], method=method)
            if table == "endpoints":
                rows = pick(rows, group="central")
            for j, rule in enumerate(RULES):
                sample = rows if table == "work" else pick(rows, rule=rule)
                if any(q.get("invalid", 0) for q in sample):
                    continue
                values = [scale * q[key or rule+"_32"] for q in sample]
                x = i+(j-1)*.233
                y = mean(values)
                panel.plot([x, x], [min(values), max(values)], marker="_", color=INK, lw=1.5)
                panel.plot(x, y, marker="o", ms=8, color=COLORS[j])
                panel.annotate(f"{y:.3g}", (x, max(values)), xytext=(0, 7),
                               textcoords="offset points", ha="center", color=COLORS[j], size=9.6)
    fig.text(.05, .068, "All vertical axes use logarithmic scales. Work uses the 32-panel reference on selected faces.",
             color=GREY)
    fig.text(.05, .038, "The remaining panels use the central 128 labels. Neither correction changes the archived evolution.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"motion.png", dpi=165)
