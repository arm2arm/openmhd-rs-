"""One disk galaxy forms stars.

    star_formation.py RUN OUT.mp4 [FRAME PICTURE.png]

RUN is a run folder of `examples/galaxy.rs`.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from common import film, place, write
from matplotlib.colors import LogNorm

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks/galaxy/merger-3d"))
import movie

plt = movie.plt
movie.PIXELS = 800
S, EDGE, HALF = 640, 288, 15


def picture(k, out):
    time, gas, rest = movie.read(SNAPS[k])
    stars = rest[rest[:, 4] > 0]
    fresh = stars[(stars[:, 4] == 3) & (time - stars[:, 5] < 0.02)]
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor="black")
    for c, (p, size, limits, colours, name) in enumerate((
            (gas, 0.5 * (gas[:, 3] / gas[:, 4]) ** (1 / 3), (0.1, 300), "inferno", "Gas"),
            (stars, np.full(len(stars), 0.1), (0.3, 3000), "bone", "Stars"))):
        for r, axis in enumerate((1, 2)):
            tall = (S, EDGE)[r]
            a = place(f, 40 + c * (S + 6), (336, 42)[r], S, tall, facecolor="black")
            image = movie.deposit(p[:, 0], p[:, axis], p[:, 3], size, HALF)
            a.imshow(np.maximum(image, limits[0]), norm=LogNorm(*limits), cmap=colours, origin="lower", extent=[-HALF, HALF] * 2,
                     interpolation="bilinear", aspect="auto")
            if c:
                a.plot(fresh[:, 0], fresh[:, axis], ".", color="#5fb4ff", ms=3, alpha=0.7)
            a.set(xlim=(-HALF, HALF), ylim=(-HALF * tall / S, HALF * tall / S), xticks=[], yticks=[])
            a.spines[:].set_color("#333333")
            a.text(0.02, (0.975, 0.95)[r], name + (" from above", " from the side")[r], transform=a.transAxes, va="top", color="white", fontsize=15)
            if not c and not r:
                a.plot([-14, -9], [-13.9] * 2, color="white", lw=2)
                a.text(-11.5, -13.6, "5 kpc", color="white", ha="center", va="bottom", fontsize=13)
    write(f, 40, 1010, "A disk galaxy forms stars", 27, color="white")
    write(f, 1880, 1010, f"{time * 1000:.0f} million years", 27, color="white", ha="right")
    write(f, 1390, 950, "Blue dots: stars younger than 20 million years", 14, color="#8cc8ff")
    past = TIME <= time + 1e-6
    for i, (name, y, top) in enumerate((("New stars per year (suns)", RATE, 11), ("New stars, total (billion suns)", TOTAL, 4))):
        a = place(f, 1430, (550, 90)[i], 450, 330, facecolor="black")
        a.plot(1000 * TIME, y, color="#555555", lw=1)
        a.plot(1000 * TIME[past], y[past], color="#5fb4ff", lw=2.4)
        a.set(xlim=(0, 1000 * TIME[-1]), ylim=(0, top))
        a.set_title(name, loc="left", color="white", fontsize=16)
        a.tick_params(colors="#aaaaaa", labelsize=12)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#666666")
        a.grid(axis="y", color="#222222")
    write(f, 1880, 42, "million years", 13, color="#aaaaaa", ha="right")
    f.savefig(out, facecolor="black")
    plt.close(f)


if __name__ == "__main__":
    SNAPS = sorted(Path(sys.argv[1]).glob("snap-*.bin"))
    rows = list(csv.DictReader(open(f"{sys.argv[1]}/history.tsv"), delimiter="\t"))[1:]
    TIME, RATE, TOTAL = (np.array([float(r[k]) for r in rows]) for k in ("gyr", "sfr", "young_mass"))
    TOTAL = TOTAL * 10
    if len(sys.argv) > 3:
        picture(int(sys.argv[3]), sys.argv[4])
    else:
        film(sys.argv[2], picture, range(len(SNAPS)), 10, 1, 2)
