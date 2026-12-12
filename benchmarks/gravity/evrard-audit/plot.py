#!/usr/bin/env python3
"""Compare archived density and source positions with the pilot's t=0 target."""

import json
from pathlib import Path
import sys

import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.patches import Circle
from matplotlib.ticker import PercentFormatter
import numpy as np

from pilot_profile import AMBIENT, ARCHIVE, BOX, SHA, read_states, target


def plot(path):
    audit = json.loads(ARCHIVE.with_name("profile.json").read_text())
    if audit["source_sha256"] != SHA:
        raise ValueError("Wrong pilot profile")
    rows = audit["initial_mass_profile_sobol_2pow20"]
    cells = read_states()[0]
    # Independently assign each pixel to the nearest periodic 3D generator.
    n = 640
    x = (np.arange(n) + 0.5) * BOX / n - BOX / 2
    distance = np.full((n, n), np.inf)
    density = np.zeros_like(distance)
    for row in cells:
        a, b, z = row[5:8] - BOX / 2
        dx, dy = np.abs(x - a), np.abs(x - b)
        d2 = np.minimum(dx, BOX - dx)**2 + np.minimum(dy, BOX - dy)[:, None]**2 + z*z
        new = d2 < distance
        density[new] = row[13]
        distance[new] = d2[new]

    fig = plt.figure(figsize=(12, 6), facecolor="white")
    ink, gray, blue, red = "#132b42", "#4b5c72", "#116e85", "#bc4620"
    fig.text(.055, .917, "The 100-cell cloud starts too spread out", color=ink,
             fontsize=20, weight="bold")
    fig.text(.055, .857, "Archived REANA pilot   /   t = 0   /   periodic box, before the first gravity kick",
             fontsize=11, color=gray)
    a = fig.add_axes([.063, .185, .3, .6])
    b = fig.add_axes([.54, .185, .414, .6])
    im = a.imshow(density, extent=(-2, 2, -2, 2), origin="lower", interpolation="nearest",
                  cmap="magma", norm=LogNorm(AMBIENT, 1.1))
    a.add_patch(Circle((0, 0), 1, ec="#68f3de", lw=1.8, fill=False))
    a.set(xlabel="x / R", ylabel="y / R", xticks=range(-2, 3), yticks=range(-2, 3))
    a.text(.5, .057, "Circle  =  intended edge", color="#88f8ea", fontsize=10,
           ha="center", transform=a.transAxes)
    a.set_title("Gas density on the central plane", loc="left", fontsize=12, color=ink, pad=9)
    bar = fig.colorbar(im, cax=fig.add_axes([.376, .185, .013, .6]))
    bar.set_label("Density  [M / R³]", color=gray)
    bar.ax.tick_params(colors=gray)
    b.set_title("Cloud mass inside each radius", loc="left", fontsize=12, color=ink, pad=9)
    b.set(xlim=(0, 1.5), ylim=(0, 1.065), xticks=np.arange(0, 1.51, 0.25), xlabel="Radius  r / R")
    b.yaxis.set_major_formatter(PercentFormatter(1))
    b.grid(axis="y", color="#dce4ec", linewidth=.7)
    b.spines[["top", "right"]].set_visible(False)
    b.axvline(1, color=gray, linestyle=":", lw=1.1)
    r = np.linspace(0, 1.5, 301)
    b.plot(r, [target(v) for v in r], color=ink, ls="--", lw=1.8, label="Target cloud")
    radii = np.linalg.norm(cells[:, 8:11] - BOX / 2, axis=1)
    order = np.argsort(radii)
    mass = cells[:, 12] - AMBIENT*cells[:, 11]
    b.step(np.r_[0, radii[order]], np.r_[0, mass[order].cumsum()], where="post",
           color=red, linewidth=1.45, label="Gravity sources before CIC")
    b.plot([0] + [e["radius"] for e in rows], [0] + [e["cell_averages"] for e in rows],
           "o-", lw=2.2, ms=5, color=blue, label="Cell averages")
    edge = next(e for e in rows if e["radius"] == 1)
    for key, color, xy in [("cell_averages", blue, (.68, .69)),
                            ("centroid_sources_before_cic", red, (1.13, .455))]:
        y = edge[key]
        b.annotate(f"{y:.2%}", xy=(1, y), xytext=xy, weight="bold", color=color, fontsize=11,
                   arrowprops=dict(arrowstyle="-", color=color))
    b.legend(loc="upper left", frameon=False, labelcolor=ink, fontsize=10)
    for axis in (a, b):
        axis.tick_params(colors=gray)
        axis.xaxis.label.set_color(gray)
        axis.yaxis.label.set_color(gray)
    fig.text(.055, .037, "The mass curves exclude the uniform background. The gravity sources are the cell masses at their centroids.",
             fontsize=10, color=gray)
    fig.savefig(Path(path), dpi=156)


if __name__ == "__main__":
    plot(sys.argv[1])
