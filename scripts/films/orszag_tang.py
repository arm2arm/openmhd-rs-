"""The two meshes of scripts/plot_orszag_tang_mesh_movie.py on a 16:9 picture.

    orszag_tang.py OUT.mp4 [FRAME PICTURE.png]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import plot_orszag_tang_mesh_movie as m
from common import film

plt = m.plt
LEFT, RIGHT, WIDE, TALL, LOW = 0.05, 0.517, 0.433, 0.7698, 0.118


def picture(k, out):
    f = plt.figure(figsize=(12.8, 7.2), dpi=150, facecolor=m.PAPER)
    m.label(f, LEFT, 0.957, "Orszag–Tang vortex", 22, family="DejaVu Serif")
    m.label(f, 0.31, 0.953, "Two moving meshes in the same flow of magnetised gas", 12, m.MUTED)
    m.label(f, RIGHT + WIDE, 0.955, f"t = {FIXED.times[k]:.3f}", 18, ha="right", family="DejaVu Sans Mono")
    for x, data, name in ((LEFT, FIXED, "Fixed number of cells"), (RIGHT, ADAPTIVE, "Cells split and merge")):
        m.draw_panel(m.panel(f, (x, LOW, WIDE, TALL), 0.5), data, k)
        m.label(f, x, 0.908, name, 13, weight="bold")
        m.label(f, x + WIDE, 0.908, f"{int(data.metrics[k]['cells']):,} cells", 12, ha="right")
    m.legend(f, LEFT, 0.082, 0.028, m.FINE, "finer cells wanted")
    m.legend(f, 0.25, 0.082, 0.028, m.COARSE, "coarser cells wanted")
    row = ADAPTIVE.metrics[k]
    m.label(f, RIGHT + WIDE, 0.082, f"{int(row['splits']):,} cells split, {int(row['removals']):,} removed so far", 11, m.MUTED, ha="right")
    end = RIGHT + WIDE
    for x, colour, wide in ((end, "#c6d1d1", 1.2), (LEFT + (end - LEFT) * FIXED.times[k] / m.PERIOD, m.FINE, 2.4)):
        f.add_artist(m.Line2D([LEFT, x], [0.035] * 2, transform=f.transFigure, lw=wide, color=colour))
    f.savefig(out, facecolor=m.PAPER)
    plt.close(f)


if __name__ == "__main__":
    folder = ROOT / "docs/galaxy/results/orszag_tang_mesh_movie"
    FIXED, ADAPTIVE = m.Frames(folder / "fixed-count", "fixed-count"), m.Frames(folder / "adaptive", "adaptive")
    if len(sys.argv) > 2:
        picture(int(sys.argv[2]), sys.argv[3])
    else:
        film(sys.argv[1], picture, range(len(FIXED.times)), 30, 0.5, 1, 27)
