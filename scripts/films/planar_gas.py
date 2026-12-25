"""Gas and dark matter of benchmarks/cosmology/planar-gas on a 16:9 picture.

    planar_gas.py ARCHIVE frames.gz OUT.mp4 [FRAME PICTURE.png]
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/cosmology/planar-gas"))
import matplotlib

matplotlib.use("Agg")
import plot_gas as m
from common import film

plt = m.plt


def picture(k, out):
    s = SAMPLES[k]
    f = plt.figure(figsize=(15.2, 8.55), dpi=1920 / 15.2, facecolor=m.DARK)
    f.text(0.042, 0.915, "Gas and dark matter in a 50 Mpc/h square", size=25, weight="bold", color=m.WHITE)
    f.text(0.977, 0.915, f"z = {s.z:.2f}", ha="right", size=25, color=m.SKY, weight="bold")
    f.text(0.042, 0.845, f"{len(s.dm):,} dark matter particles     /     {len(s.x):,} moving gas cells     /     {len(s.x) - len(s.dm):,} added"
           f"     /     densest gas {s.density.max():.1f}× the mean", color=m.PALE, size=14)
    m.row(f, 1.75, s, FOCUS, NORM, True, True)
    m.legend(f, NORM, 0.075)
    f.savefig(out, facecolor=m.DARK)
    plt.close(f)


if __name__ == "__main__":
    record, SAMPLES = m.read(Path(sys.argv[1]), Path(sys.argv[2]))
    FOCUS, NORM = m.window(SAMPLES[-1]), m.limits(record)
    if len(sys.argv) > 4:
        picture(int(sys.argv[4]), sys.argv[5])
    else:
        film(sys.argv[3], picture, range(len(SAMPLES)), 7, 1, 2)
