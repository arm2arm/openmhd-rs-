"""Plot central endpoint errors and the pressure contributions for every live mode."""
import argparse
from pathlib import Path
from statistics import mean

from outcome import METHODS, MODES, pick, verify
from plot import BLUE, GREY, GRID, INK, RUST, TEAL, TITLES, Patch, plt

TRIALS = ("native", *METHODS)
COLORS = (BLUE, TEAL, RUST)


def figure(data):
    fig, axes = plt.subplots(2, 2, figsize=(12.2, 9.5), sharey="row")
    fig.subplots_adjust(left=.095, right=.965, top=.78, bottom=.13, wspace=.105, hspace=.60)
    fig.text(.05, .94, "Entropy improves as pressure errors grow on the quiet mesh",
             size=18, weight="bold")
    fig.text(.05, .895, "Central 128 labels   •   first gas step reaching two shock spacings   •   three tiles per mesh",
             size=11.8, color=GREY)
    shown = [Patch(color=color, label=method.title()) for method, color in zip(TRIALS, COLORS)]
    fig.legend(handles=shown, loc="upper left", ncol=3, bbox_to_anchor=(.04, .878), frameon=False)
    for j, mode in enumerate(MODES):
        ax, pressure = axes[:, j]
        for panel in (ax, pressure):
            panel.spines[:].set_visible(False)
            panel.set_axisbelow(True)
            panel.grid(axis="y", color=GRID)
            panel.tick_params(length=0, pad=5)
            panel.axhline(0, color=GREY, lw=.9)
        ax.set_title(TITLES[mode], loc="left", size=14, weight="bold", pad=10)
        ax.set_xticks(range(3), ("Log entropy", "Density", "Pressure"))
        pressure.set_xticks(range(5), ("Initial", "Faces", "Sweep", "Integration", "Final"))
        for k, (method, color) in enumerate(zip(TRIALS, COLORS)):
            end = pick(data["endpoints"], mode=mode, method=method, band=.5)
            terms = pick(data["errors"], mode=mode, method=method, band=.5)
            bars = [[q[field] for q in end] for field in ("mae", "density_mae", "pressure_mae")]
            parts = [[q["pressure"] for q in pick(terms, term=term)]
                     for term in ("initial", "faces", "slip", "integration", "final")]
            for panel, group in ((ax, bars), (pressure, parts)):
                for pos, values in enumerate(group):
                    x = pos + (k-1)*.25
                    panel.bar(x, mean(values), width=.235, color=color)
                    panel.plot([x, x], [min(values), max(values)], color=INK, marker="_", lw=1.3)
        if j == 0:
            ax.set_ylabel("Mean absolute error", color=GREY)
            pressure.set_ylabel("Signed pressure error", color=GREY)
    fig.text(.05, .455, "Contributions to the pressure error", size=14, weight="bold")
    fig.text(.05, .42, "Integration includes time quadrature and changing face geometry. The change between steps is below the plot scale.",
             color=GREY)
    fig.text(.05, .056, "Density and pressure use fractional errors relative to the exact cell averages. Whiskers span the three tiles.",
             color=GREY)
    return fig


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    folder = parser.parse_args().directory
    folder.mkdir(exist_ok=True, parents=True)
    figure(verify()).savefig(folder/"evolution.png", dpi=165)
