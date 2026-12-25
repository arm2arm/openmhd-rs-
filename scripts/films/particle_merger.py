"""The merger of 200 particles of scripts/plot_nbody_merger_triptych.py on a 16:9 picture.

    particle_merger.py OUT.mp4 [FRAME PICTURE.png]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import numpy as np
import plot_nbody_merger_triptych as m
from common import film, place, write
from matplotlib.collections import LineCollection

plt, INK, MUTED = m.plt, m.INK, m.MUTED


def picture(i, out):
    plt.rcParams.update({"font.family": "DejaVu Sans", "text.color": INK})
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=m.BG)
    write(f, 50, 1006, "A tiny galaxy merger", 30, weight="bold")
    write(f, 50, 968, "Two groups of 100 equal particles, moved only by their own gravity", 15, color=MUTED)
    write(f, 1870, 1010, f"t = {TIME[i]:.2f} of {TIME[-1]:.0f}", 24, ha="right")
    p = X[i]
    view = np.all(np.abs(p) <= HALF, axis=1)
    thin = view & (p[:, 2] >= BOTTOM) & (p[:, 2] <= 0)

    a = m.frame_axes(f, [30 / 1920, 80 / 1080, 1060 / 1920, 800 / 1080], HALF)
    m.add_lines(a, m.box_edges(HALF, -HALF[2], HALF[2]), "#657a91", 0.9, 0.53, 1)
    m.triad(a)
    past = X[max(0, i - 5) : i + 1]
    if len(past) > 1:
        lines = np.stack([past[:-1], past[1:]], axis=2)
        inside = np.all(np.abs(lines) <= HALF, axis=(2, 3))
        tint = np.broadcast_to(np.array([m.to_rgba(c) for c in m.COLORS])[LABELS], (*inside.shape, 4)).copy()
        tint[:, :, 3] = np.linspace(0.08, 0.5, 5)[5 - len(inside) :, None]
        a.add_collection(LineCollection(m.project(lines[inside]), colors=tint[inside], linewidths=1.3, capstyle="round", zorder=3))
    m.set_dots(m.dots(a), p[view], LABELS[view], 55)
    write(f, 50, 905, "Particles and their recent paths", 19, weight="bold")
    m.legend(f, 50 / 1920, 50 / 1080, "", m.COLORS[0])
    m.legend(f, 230 / 1920, 50 / 1080, "", m.COLORS[1])
    write(f, 80, 52, "galaxy A", 14, color=MUTED, va="center")
    write(f, 260, 52, "galaxy B", 14, color=MUTED, va="center")
    write(f, 420, 52, f"{view.sum()} of 200 particles inside the box", 14, color=MUTED, va="center")

    write(f, 1150, 905, "Density, seen along z", 19, weight="bold")
    wide = 640
    a = place(f, 1190, 900 - 20 - round(wide * EXTENT_RATIO), wide, round(wide * EXTENT_RATIO))
    a.imshow(LEVELS[i], origin="lower", extent=EXTENT, cmap="magma", vmin=0, vmax=255, interpolation="bilinear", aspect="auto")
    a.set(xticks=[-4, -2, 0, 2, 4], yticks=[-2, 0, 2])
    a.tick_params(colors=MUTED, labelsize=12)
    a.spines[:].set_color("#53647b")

    write(f, 1150, 385, "Mesh cells of a thin slice", 19, weight="bold")
    a = m.frame_axes(f, [1130 / 1920, 75 / 1080, 760 / 1920, 300 / 1080], HALF)
    slab = m.box_edges(HALF, BOTTOM, 0)
    tall = m.project(slab.reshape(-1, 3))[:, 1]
    a.set_ylim(tall.min() - 0.1, tall.max() + 0.1)
    m.add_lines(a, slab[:4], m.WIRE, 0.8, 0.5, 1)
    m.add_lines(a, slab[4:8], m.SECTION, 1.1, 0.7, 3)
    m.add_lines(a, slab[8:], m.WIRE, 0.8, 0.5, 1)
    for (edges, offsets), colour, width, alpha, order in zip(LAYERS, (m.WIRE, m.SECTION), (0.8, 1.4), (0.52, 0.91), (2, 4)):
        m.add_lines(a, edges[offsets[i] : offsets[i + 1]] / SCALE, colour, width, alpha, order)
    m.set_dots(m.dots(a), p[thin], LABELS[thin], 24)
    write(f, 1190, 52, "blue: edges of the cells       green: cut through the middle", 14, color=MUTED, va="center")
    f.savefig(out, facecolor=m.BG)
    plt.close(f)


if __name__ == "__main__":
    folder = ROOT / "docs/data/nbody_merger_100"
    run, _, TIME, X, LABELS, _, LEVELS, EXTENT, _ = m.read_inputs(folder)
    _, HALF, BOTTOM, SCALE, LAYERS = m.read_mesh(folder, run, TIME)
    EXTENT_RATIO = (EXTENT[3] - EXTENT[2]) / (EXTENT[1] - EXTENT[0])
    if len(sys.argv) > 2:
        picture(int(sys.argv[2]), sys.argv[3])
    else:
        film(sys.argv[1], picture, range(len(TIME)), 20, 0.5, 1)
