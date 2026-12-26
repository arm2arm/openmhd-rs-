#!/usr/bin/env python3
"""Plot the two independent calculations on the same scales."""
from pathlib import Path
import sys

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np

from check import load, PAIRS, RATIOS

mpl.rcParams.update({"font.size": 11, "axes.labelsize": 12, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.edgecolor": "#526477",
                     "text.color": "#142b42", "axes.labelcolor": "#142b42",
                     "xtick.color": "#354b5e", "ytick.color": "#354b5e",
                     "mathtext.fontset": "dejavusans", "savefig.facecolor": "white"})


def plot(mode, subtitle):
    fig = plt.figure(figsize=(9.2, 11.6))
    layout = fig.add_gridspec(3, 2, left=.10, right=.965, bottom=.096, top=.827,
                              wspace=.26, hspace=.29, width_ratios=(1.34, 1))
    fig.text(.055, .96, "Gas density in vertical equilibrium", size=21, weight="bold")
    fig.text(.056, .93, subtitle, size=13, color="#395878")
    colours = plt.get_cmap("tab10").colors[1:6]
    keys = [Line2D([], [], lw=2.8, color=c, label=f"({g:g}, {d:g})")
            for c, (g, d) in zip(colours, PAIRS)]
    keys.insert(0, Line2D([], [], lw=0, label=r"$(Q_g^{3D}, Q_d^{3D})$"))
    fig.legend(handles=keys, loc="center", bbox_to_anchor=(.50, .893), ncol=6,
               frameon=False, handlelength=1.2, columnspacing=1.35, fontsize=10.4)
    q = np.geomspace(.01, 100, 101)
    for row, xi in enumerate(RATIOS):
        profiles, grid = map(np.array, load(mode, xi))
        ax, heat = fig.add_subplot(layout[row, 0]), fig.add_subplot(layout[row, 1])
        if not row:
            ax.set_title("Gas profile", loc="left", weight="bold", pad=10)
            heat.set_title(r"Model error  ·  $\log_{10}\epsilon$", loc="left", weight="bold", pad=10)
        for k, c in enumerate(colours):
            x = profiles[:, 0]
            ax.semilogx(x, profiles[:, 2*k+1], lw=.9, color=c, marker="o",
                        mfc="white", ms=4.2, mew=.9, markevery=8)
            ax.semilogx(x, profiles[:, 2*k+2], linestyle="none", color=c, marker="x",
                        ms=4.5, mew=1, markevery=(4, 8))
        ax.set(xlim=(.01, 10), ylim=(-.025, 1.034), ylabel=r"$\rho_g(z) / \rho_g(0)$")
        ax.grid(axis="y", color="#e2e8ef", lw=.65)
        ax.text(.045, .78, rf"$\tilde\xi = {xi}$", transform=ax.transAxes,
                fontsize=14, bbox=dict(facecolor="white", edgecolor="none", pad=2))
        if not row:
            ax.legend(handles=[Line2D([], [], color="#253f59", marker=m, mfc="white",
                                       ls="none", label=l) for m, l in
                               (("o", "Numerical"), ("x", "Approximation"))],
                      loc="lower left", frameon=False, fontsize=10, handletextpad=.1)
        image = heat.pcolormesh(q, q, grid, shading="gouraud", vmin=-8.8, vmax=-2.5,
                                cmap="viridis", rasterized=True)
        heat.set(xscale="log", yscale="log", xlim=(.01, 100), ylim=(.01, 100),
                 ylabel=r"$Q_d^{3D}$")
        levels = [v for v in range(-8, -2) if grid.min() < v < grid.max()]
        contours = heat.contour(q, q, grid, levels=levels, linewidths=1.1,
                                linestyles="solid", colors="#f9524d")
        for t in heat.clabel(contours, fmt="%d", fontsize=9, colors="white", inline=False):
            if any(abs(np.log10(v)) > 1.87 for v in t.get_position()):
                t.set_visible(False)
            t.set_bbox(dict(boxstyle="round,pad=.11", fc="#9e2732", ec="none"))
        if row == 2:
            ax.set_xlabel(r"Height  $z/H_g$")
            heat.set_xlabel(r"$Q_g^{3D}$")
    cb = fig.colorbar(image, cax=fig.add_axes([.604, .022, .36, .012]),
                      orientation="horizontal", ticks=range(-8, -2))
    cb.ax.tick_params(labelsize=9, pad=2)
    fig.text(.056, .023, "OpenMHD-RS   /   Rendon Restrepo et al. (2025), Fig. 4", size=9, color="#57718a")
    fig.savefig(Path(__file__).parent / (mode + ".png"), dpi=190)
    if len(sys.argv) > 1:
        fig.savefig(Path(sys.argv[1]) / (mode + ".pdf"), dpi=240)
    plt.close(fig)


plot("printed", "Equations as printed   ·   Eqs. 19, 22–23 and 25")
plot("comparison", "Alternative normalization   ·   Exploratory comparison")
