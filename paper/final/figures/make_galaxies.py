"""Galaxy pictures added in version 6.

usage: make_galaxies.py MOVIE_PY ALONE.bin MERGER.bin...  (six of the first passage, then those of the merger)

MOVIE_PY is benchmarks/galaxy/merger-3d/movie.py, which reads the snapshots and
projects them. The snapshots are not in the repository.
"""

import importlib.util
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("movie", sys.argv[1])
movie = importlib.util.module_from_spec(spec)
spec.loader.exec_module(movie)
GAS, STARS = ("inferno", (0.1, 300)), ("bone", (0.3, 3000))


def draw(panel, snapshot, kind, axis, half, centre):
    time, gas, rest = snapshot
    stars = rest[rest[:, 4] > 0]
    if kind == "gas":
        points, width, (colours, limits) = gas, 0.5 * (gas[:, 3] / gas[:, 4]) ** (1 / 3), GAS
    else:
        points, width, (colours, limits) = stars, np.full(len(stars), 0.1), STARS
    x, y = points[:, 0] - centre[0], points[:, axis] - centre[axis]
    image = movie.deposit(x, y, points[:, 3], width, half)
    panel.imshow(np.maximum(image, limits[0]), norm=LogNorm(*limits), cmap=colours, origin="lower",
                 extent=[-half, half, -half, half], interpolation="bilinear")
    if kind == "stars":
        young = stars[(stars[:, 4] == 3) & (time - stars[:, 5] < 0.02)]
        panel.plot(young[:, 0] - centre[0], young[:, axis] - centre[axis], ".", color="#5fb4ff", ms=0.9, alpha=0.8)
    panel.set(xlim=(-half, half), ylim=(-half, half), xticks=[], yticks=[])
    for side in panel.spines.values():
        side.set_visible(False)


def note(panel, text, half, bar=None):
    panel.text(0.04, 0.95, text, transform=panel.transAxes, color="white", va="top", fontsize=8)
    if bar:
        panel.plot([-0.92 * half, -0.92 * half + bar], [-0.9 * half] * 2, color="white", lw=1.5)
        panel.text(-0.92 * half, -0.86 * half, f"{bar:g} kpc", ha="left", va="bottom", color="white", fontsize=8)


alone = movie.read(Path(sys.argv[2]))
figure, panels = plt.subplots(1, 4, figsize=(7.1, 1.8), dpi=300, gridspec_kw={"wspace": 0.03})
for panel, (kind, axis, text) in zip(panels, (("gas", 1, "gas, from above"), ("stars", 1, "stars, from above"),
                                              ("gas", 2, "gas, from the side"), ("stars", 2, "stars, from the side"))):
    draw(panel, alone, kind, axis, 15, np.zeros(3))
    note(panel, text, 15, 10 if panel is panels[0] else None)
figure.savefig(HERE / "v6_galaxy.png", bbox_inches="tight", pad_inches=0.02)
print("alone", alone[0])

pairs = [movie.read(Path(p)) for p in sys.argv[3:]]
for name, some, half, bar in (("v9_merger_passage", pairs[:6], 75, 50), ("v12_merger_final", pairs[6:], 40, 20)):
    if not some:
        continue
    figure, panels = plt.subplots(2, len(some), figsize=(7.1, 7.2 / len(some) * 2), dpi=300,
                                  gridspec_kw={"wspace": 0.03, "hspace": 0.03})
    for column, pair in enumerate(some):
        old = pair[2][pair[2][:, 4] == 2]
        centre = old[:, :3].mean(axis=0)
        print("pair", pair[0], centre)
        draw(panels[0, column], pair, "gas", 1, half, centre)
        draw(panels[1, column], pair, "stars", 1, half, centre)
        note(panels[0, column], f"{pair[0]:.2f} Gyr", half, bar if column == 0 else None)
    figure.savefig(HERE / f"{name}.png", bbox_inches="tight", pad_inches=0.02)
