"""Show quiet mesh errors and the three signed integration contributions."""
import argparse
from pathlib import Path
from statistics import mean

from partition import FACTORS, METHODS, PARTS, pick, verify
from plot import BLUE, GREY, GRID, INK, RUST, TEAL, VIOLET, Patch, plt

COLORS = (BLUE, TEAL, RUST)
TITLES = (("Log entropy", "mae"), ("Density", "density_mae"), ("Pressure", "pressure_mae"))
CLOCKS = ("0.30", "0.15", "0.075")


def bars(panel, k, color, groups):
    for j, values in enumerate(groups):
        x = j + (k-1)*.25
        panel.bar(x, mean(values), width=.235, color=color)
        panel.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.2)


def figure(data):
    fig, axes = plt.subplots(2, 3, figsize=(13.2, 9.5), sharey="row")
    fig.subplots_adjust(left=.085, right=.965, top=.775, bottom=.13, wspace=.15, hspace=.79)
    fig.text(.05, .94, "Shorter gas steps on the quiet mesh", size=20, weight="bold")
    fig.text(.05, .895, "Central 128 labels   •   first gas endpoint at two shock spacings   •   whiskers span three tiles",
             size=11.8, color=GREY)
    shown = [Patch(color=color, label=method.title()) for method, color in zip(METHODS, COLORS)]
    fig.legend(handles=shown, loc="upper left", ncol=3, bbox_to_anchor=(.04, .878), frameon=False)
    for j, (name, field) in enumerate(TITLES):
        ax, pressure = axes[:, j]
        for panel in (ax, pressure):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5)
            panel.set_xticks(range(3), CLOCKS)
            panel.axhline(0, color=GREY, lw=.9)
        ax.set_title(name, loc="left", size=14, weight="bold", pad=10)
        pressure.set_title(METHODS[j].title(), loc="left", size=14, weight="bold", pad=10)
        for k, method in enumerate(METHODS):
            rows = pick(data["endpoints"], method=method, band=.5)
            bars(ax, k, COLORS[k], [[q[field] for q in pick(rows, factor=r)] for r in FACTORS])
        for k, term in enumerate(PARTS):
            parts = pick(data["errors"], method=METHODS[j], term=term, band=.5)
            bars(pressure, k, (TEAL, VIOLET, RUST)[k],
                 [[q["pressure"] for q in pick(parts, factor=r)] for r in FACTORS])
        if j == 0:
            ax.set_ylabel("Mean absolute error", color=GREY)
            pressure.set_ylabel("Signed contribution", color=GREY)
    fig.text(.05, .455, "What contributes to the integration error in pressure?", size=14, weight="bold")
    shown = [Patch(color=c, label=s) for c, s in zip((TEAL, VIOLET, RUST),
             ("Time sampling on fixed cells", "Time and shape interaction", "Moving volume"))]
    fig.legend(handles=shown, loc="upper left", ncol=3, bbox_to_anchor=(.04, .44), frameon=False)
    fig.text(.05, .05, "Horizontal axes show the gas Courant number. Density and pressure errors are fractions of the exact averages on the evolving cells.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"clock.png", dpi=165)
