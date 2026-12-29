"""Still pictures of the barred galaxies without and with a black hole, from benchmarks/galaxy/bar/maps. Needs Matplotlib."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize

HERE = Path(__file__).resolve().parent
MAPS = HERE.parents[2] / "benchmarks/galaxy/bar/maps"
COLOURS = ("#257de0", "#f47230")
plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "text.color": "#191919"})
WIDE, LEFT, RIGHT, GAP = 7.1, 0.30, 0.56, 0.03  # inches


def draw(rows, columns, name, breaks):
    """Rows of (image list, colour map, limits, side label, colour) with a colour bar for each block of two rows."""
    side = (WIDE - LEFT - RIGHT - (len(columns) - 1) * GAP) / len(columns)
    tall = 0.22 + len(rows) * (side + GAP) + 0.07 * breaks + 0.03
    f = plt.figure(figsize=(WIDE, tall))
    top, axes = tall - 0.22, []
    for r, (images, cmap, limits, label, colour, bar) in enumerate(rows):
        if r and r % 2 == 0:
            top -= 0.07
        line = []
        for c, image in enumerate(images):
            a = f.add_axes([(LEFT + c * (side + GAP)) / WIDE, (top - side) / tall, side / WIDE, side / tall])
            shown = a.imshow(image, origin="lower", extent=(-10, 10, -10, 10), cmap=cmap, norm=Normalize(*limits), interpolation="bilinear")
            a.set(xticks=[], yticks=[], xlim=(-10, 10), ylim=(-10, 10))
            a.spines[:].set_visible(False)
            line.append(a)
            if r == 0:
                a.set_title(columns[c], fontsize=8, pad=3)
        f.text(0.14 / WIDE, (top - side / 2) / tall, label, rotation=90, ha="center", va="center", color=colour, fontsize=8, weight="bold")
        if r % 2 == 1:
            b = f.add_axes([(WIDE - RIGHT + 0.06) / WIDE, (top - side) / tall, 0.09 / WIDE, (2 * side + GAP) / tall])
            ticks = np.arange(np.ceil(limits[0]), limits[1] + 0.01)
            scale = f.colorbar(shown, cax=b, ticks=ticks)
            scale.ax.set_yticklabels([f"$10^{{{int(t)}}}$" if t > 1 or t < 0 else f"{10**t:.0f}" for t in ticks], fontsize=7)
            scale.set_label(bar, fontsize=7, labelpad=1)
            scale.outline.set_visible(False)
        top -= side + GAP
        axes.append(line)
    a = axes[0][0]
    a.plot([-9, -4], [-8.8] * 2, color="white", lw=1.5)
    a.text(-6.5, -8.4, "5 kpc", color="white", ha="center", va="bottom", fontsize=7)
    return f, axes


d = np.load(MAPS / "pair.npz")
assert np.allclose(d["times"], [[0.5, 1, 2, 3]] * 2, atol=0.006)
rows = []
for k, (matter, cmap, limits) in enumerate((("stars", "bone", (0.7, 3.7)), ("gas", "inferno", (-0.7, 2.3)))):
    for i, label in enumerate(("no black hole", "black hole")):
        rows.append((d["log_maps"][k, i].astype(float), cmap, limits, f"{matter.capitalize()}, {label}", COLOURS[i], f"{matter.capitalize()}, $M_\\odot\\,\\mathrm{{pc}}^{{-2}}$"))
f, axes = draw(rows, ["0.5 Gyr", "1 Gyr", "2 Gyr", "3 Gyr"], "v25_bar_maps", 1)
for j, (x, y) in enumerate(d["holes"][1]):
    axes[3][j].plot(x, y, "o", mfc="none", mec="white", ms=5, mew=0.8)
f.savefig(HERE / "v25_bar_maps.pdf", dpi=300)

d = np.load(MAPS / "orbits.npz")
titles = ["x$_1$, along the bar", "Box", "Disc inside corotation", "Disc outside corotation"]
rows = [(d["log_maps"][i].astype(float), "bone", (-0.3, 3.4), label, COLOURS[i], "Stars per kpc$^2$") for i, label in enumerate(("No black hole", "Black hole"))]
f, axes = draw(rows, titles, "v25_orbit_maps", 0)
t = np.linspace(0, 2 * np.pi, 200)
for i in range(2):
    for j, a in enumerate(axes[i]):
        a.plot(d["corotation"][i] * np.cos(t), d["corotation"][i] * np.sin(t), color="white", lw=0.8, ls=(0, (4, 3)))
        a.text(-9.3, 9.2, f"{d['share'][i, j]:.1f}%", color="white", va="top", fontsize=9, weight="bold")
f.savefig(HERE / "v25_orbit_maps.pdf", dpi=300)
print("corotation", d["corotation"], "maxima", d["log_maps"].max((2, 3)))
