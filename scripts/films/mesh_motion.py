"""The moving mesh of scripts/plot_mesh_motion.py on a 16:9 picture.

    mesh_motion.py OUT.mp4 [FRAME PICTURE.png]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import plot_mesh_motion as m
from common import film
from matplotlib.colors import Normalize
from matplotlib.lines import Line2D

plt = m.plt


def picture(k, out):
    plt.rcParams.update({"font.size": 11})
    f = plt.figure(figsize=(12.8, 7.2), dpi=150, facecolor="white")
    for x, case, name in ((0.055, "rigid", "Moves with the gas"), (0.51, "deform", "Deforms while the gas rests")):
        a = f.add_axes([x, 0.13, 0.405, 0.72])
        image = m.draw(a, DATA[case], k, case, Normalize(0.5, 1.5))
        a.set_title("")
        a.set_title(name, fontsize=15, loc="left")
        if case == "rigid":
            a.set_ylabel("y / box length")
        else:
            a.set_yticklabels([])
    f.text(0.055, 0.94, "Two ways to move a mesh", fontsize=20, va="center")
    f.text(0.915, 0.94, f"t = {m.TIMES[k]:.3f}", fontsize=20, va="center", ha="right")
    f.legend(handles=[Line2D([], [], color=m.BLUE, marker="o", ms=5, label="mesh generators"),
                      Line2D([], [], color=m.ORANGE, marker="^", ms=7, ls="--", label="markers that move with the gas")],
             loc="lower center", ncol=2, frameon=False, fontsize=12, bbox_to_anchor=(0.485, 0.0))
    bar = f.colorbar(image, cax=f.add_axes([0.93, 0.13, 0.012, 0.72]))
    bar.set_label("cell area / its area at the start")
    f.savefig(out, facecolor="white")
    plt.close(f)


if __name__ == "__main__":
    DATA, _, _ = m.read_packet(ROOT / "tests/reference/mesh_motion")
    if len(sys.argv) > 2:
        picture(int(sys.argv[2]), sys.argv[3])
    else:
        film(sys.argv[1], picture, range(len(m.TIMES)), 6, 0.5, 1)
