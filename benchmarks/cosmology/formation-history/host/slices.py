"""Plot measured gas density on the periodic Voronoi section through each C2 anchor."""
import argparse
import json
from pathlib import Path
from struct import unpack_from
import zipfile

import matplotlib as mpl
import matplotlib.pyplot as plt
import numpy as np
from scipy.spatial import cKDTree

from measure import digest
from parent import COUNT, WIDTH
from run import CASES, epochs

HERE = Path(__file__).resolve().parent
EXTENT = 1.1  # comoving Mpc/h on either side of the anchor
PIXELS = 850


def slice_data(archive, case):
    start, _, _ = epochs(case)
    directory = HERE/"dense/evidence" if case == "z4transfer" else HERE/"evidence"
    parent = json.loads((directory/("z4.json" if case == "z4transfer" else "parent.json")).read_bytes())
    with zipfile.ZipFile(archive/case/"state.zip") as f:
        data = f.read(f"a-{start}.bin")
    if (directory/"results.json").exists():
        expected = json.loads((directory/"results.json").read_bytes())["cases"][case]["snapshot"]
        if digest(data) != expected:
            raise ValueError("unverified checkpoint")
    n = CASES[case][0]
    if COUNT % (n*1024) or unpack_from("<4Q", data, 240) != (n, COUNT, COUNT, 0):
        raise ValueError("wrong checkpoint layout")
    a, first, threshold = unpack_from("<3d", data, 272)
    if a != first or a != start:
        raise ValueError("wrong epoch")
    mass, length = unpack_from("<2d", data, 176)
    cells = np.ndarray((COUNT//256, 256, 15), "<f8", data, 2048,
                       strides=(256*120+32, 120, 8)).reshape(COUNT, 15)
    particles = np.ndarray((COUNT//256, 256, 7), "<f8", data, 2048+COUNT//256*(256*120+32),
                           strides=(256*56+32, 56, 8)).reshape(COUNT, 7)
    center = particles[parent["anchor"], 1:4]
    axis = (np.arange(PIXELS)+.5)*2*EXTENT/PIXELS-EXTENT
    x, y = np.meshgrid(axis, axis)
    points = (center+np.stack((x, y, np.zeros_like(y)), axis=-1)) % WIDTH
    owner = cKDTree(cells[:, :3], boxsize=WIDTH).query(points, workers=1)[1]
    density = (cells[:, 3]/cells[:, 6])*(mass/(a*length)**3)
    edges = np.zeros_like(owner, dtype=float)
    edges[1:] = owner[1:] != owner[:-1]
    edges[:, 1:] = np.maximum(edges[:, 1:], owner[:, 1:] != owner[:, :-1])
    dark = (particles[parent["dark_members"], 1:4]-center+WIDTH/2) % WIDTH-WIDTH/2
    dark = dark[np.abs(dark[:, 2]) <= .1]
    return np.log10(density[owner]/threshold), edges, dark, parent


def render(folder, out):
    fig = plt.figure(figsize=(11.6, 6.95), facecolor="white", dpi=160)
    ink, gray = "#172D40", "#41596C"
    fig.text(.045, .945, "Gas density in two cosmological haloes", color=ink,
             fontsize=21, fontweight="bold")
    fig.text(.046, .899, "Independent 64³ starts   ·   Voronoi sections through the selected dark matter cores",
             fontsize=12, color=gray)
    palette = mpl.colors.LinearSegmentedColormap.from_list(
        "density", ["#0b1429", "#1a3156", "#1f6179", "#269286", "#b2cb68", "#ffcb5a", "#f47733"])
    box = (-EXTENT, EXTENT, -EXTENT, EXTENT)
    for left, case in ((.046, "z4transfer"), (.453, "transfer")):
        density, edges, dark, info = slice_data(folder, case)
        counts = info["host"]["count"]
        ax = fig.add_axes((left, .192, .385, .642))
        im = ax.imshow(density, interpolation="none", origin="lower", extent=box,
                       vmin=-3.6, vmax=.3, cmap=palette)
        ax.imshow(np.ones_like(edges), vmin=0, vmax=1, cmap="gray", alpha=edges*.48,
                  origin="lower", extent=box, interpolation="none")
        ax.scatter(dark[:, 0], dark[:, 1], s=9, fc="white", lw=.4, ec="#27364d", alpha=.85)
        ax.set(xlim=box[:2], ylim=box[:2])
        ax.set_axis_off()
        ax.plot([-.97, -.47], [-.97]*2, lw=2.5, color="white", solid_capstyle="butt")
        ax.text(-.97, -.91, "0.5 cMpc/h", color="white", fontsize=9, weight="bold")
        label = f"z = {1/info['a']-1:.0f}   ·   a = {info['a']:.1f}"
        ax.text(.04, .954, label, fontsize=11, weight="bold", color="white", va="top",
                transform=ax.transAxes, bbox=dict(boxstyle="round,pad=.35", lw=0, fc="#06132c", alpha=.78))
        caption = f"{counts['dark']:,} dark particles   /   {counts['gas']:,} gas cells"
        fig.text(left, .143, caption, fontsize=12, color=ink, weight="bold")
    bar = fig.colorbar(im, cax=fig.add_axes((.866, .192, .018, .642)), ticks=[-3, -2, -1, 0])
    bar.set_ticklabels(["0.001", "0.01", "0.1", "1"])
    bar.outline.set_visible(False)
    bar.ax.tick_params(colors=gray, length=3)
    bar.ax.axhline(0, color=ink, lw=1.5)
    bar.ax.set_title("ρ / ρ$_{\\rm SF}$", pad=10, fontsize=11, color=ink)
    fig.text(.046, .082, "Colour shows gas density relative to the star-formation threshold. Thin lines trace cell boundaries.",
             fontsize=10.4, color=gray)
    fig.text(.046, .044, "White dots mark host dark matter within ±0.1 cMpc/h of the slice. Counts include the entire group.",
             fontsize=10.4, color=gray)
    fig.savefig(out, dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    render(args.folder, args.out)
