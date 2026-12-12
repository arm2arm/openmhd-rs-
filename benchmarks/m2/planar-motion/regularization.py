"""Show mesh compression, regularization and the measured pressure jump."""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

from compare import EDGES, END, GAMMA, RHO_L, load, require, sod
from plot import DATA, GRID, INK, MARK, MUTED
from replay import diagnostic


def draw(folder, output, dpi):
    report = diagnostic(folder)
    require(report["complete"] == 12, "this figure requires the full comparison")
    n = 64
    fig = plt.figure(figsize=(11.6, 7.6), facecolor="white")
    fig.text(.055, .946, "How regularization changes the moving cells", color=INK, size=19, weight="bold")
    fig.text(.055, .893, "64 × 4 × 4 periodic Voronoi mesh   ·   h is the initial cell width",
             color=MUTED, size=11)
    styles = {"centroid": dict(color=DATA, label="Centroid correction"),
              "fluid": dict(color=MARK, label="Fluid following", dashes=(4, 2))}
    fig.legend(handles=[Line2D([], [], lw=2., **st) for st in styles.values()],
               ncol=2, loc="upper right", bbox_to_anchor=(.97, .935), frameon=False, labelcolor=INK)
    widths, pressure, wave, shock = [fig.add_axes((x, y, .38, .258))
                                    for y in (.557, .135) for x in (.094, .581)]
    for ax, title in zip((widths, pressure, wave, shock),
                         ("Cell widths across the shock tube", "Pressure at the right shock",
                          "Generator offset in the wave", "Generator offset in the shock tube")):
        ax.set_title(title, fontsize=12.8, weight="bold", color=INK, loc="left", pad=14)
        ax.spines[["top", "right"]].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(GRID)
        ax.grid(axis="y", color=GRID, lw=.7)
        ax.set_axisbelow(True)
        ax.tick_params(length=0, pad=5, labelsize=10, colors=MUTED)
        ax.set_xlabel("Position  x" if ax in (widths, pressure) else "Simulation time", color=MUTED)
    for ax in (wave, shock):
        ax.set_ylabel("RMS distance / h", color=MUTED)
    wave.set_xlim(0, END["wave"])
    shock.set_xlim(0, END["sod"])
    widths.set_xlim(.55, 1)
    widths.set_ylabel("Cell width / h", color=MUTED)
    widths.axhline(1., color=INK, lw=1.1)
    pressure.set_xlim(.785, .925)
    pressure.set_ylabel("Pressure", color=MUTED)
    t = END["sod"]
    x = np.linspace(*pressure.get_xlim(), 3001)
    contact, front = .75 + EDGES[-2:]*t
    p_exact = np.where(x < contact, sod(x, t)**GAMMA,
                       np.where(x < front, RHO_L**GAMMA, .1))
    pressure.plot(x, p_exact, color=INK, lw=1.4)
    pressure.annotate("Exact front", (front, .23), (.885, .265), color=INK, fontsize=10,
                      arrowprops=dict(arrowstyle="-", lw=1., color=INK))
    pressure.set_ylim(.065, .38)
    for name in ("fluid", "centroid"):
        for problem, ax in (("wave", wave), ("sod", shock)):
            key = f"p-{problem}-{name}-{n}"
            frames, _ = load(folder / (key + ".gz"), problem, n)
            time = frames[:, 0, 1]
            offset = n*np.sqrt(np.mean((frames[:, :, 3] - frames[:, :, 4])**2, axis=1))
            require(np.isclose(offset[-1], report["outcomes"][key]["final_rms_offset_in_h"]),
                    "offset and archive differ")
            ax.plot(time, offset, lw=2, **styles[name])
            if problem == "sod":
                cells = frames[-1]
                widths.plot(cells[:, 4], n * cells[:, 5], lw=1.8, **styles[name])
                pressure.plot(cells[:, 4], cells[:, 7], marker="o" if name == "centroid" else "s",
                              ms=4.5, mfc="white", lw=1.6, **styles[name])
    for ax in (wave, shock):
        ax.set_ylim(0, 1.10 * max(line.get_ydata().max() for line in ax.lines))
    fig.text(.055, .026, "Offsets measure the distance from each generator to its Voronoi centroid. "
             "All cells keep the same identity throughout the run.", color=MUTED, fontsize=10)
    fig.savefig(output, dpi=dpi)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dpi", type=int, default=160)
    args = parser.parse_args()
    draw(args.archive, args.output, args.dpi)
