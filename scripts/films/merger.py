"""Two galaxies merge, standard run beside the finer one.

    merger.py STANDARD FINER CONTROL CENTRES.txt OUT.mp4 [FRAME PICTURE.png]

The first three are run folders of `examples/galaxy.rs`, CENTRES.txt the distances of the two centres.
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
movie.PIXELS = 640
S, GAP = 496, 4
NAMES, COLOURS = ("Standard", "Finer"), ("#f47230", "#1fc08f")


def history(folder):
    rows = list(csv.DictReader(open(f"{folder}/history.tsv"), delimiter="\t"))[1:]
    return np.array([[float(r[k]) for k in ("gyr", "sfr", "young_mass")] for r in rows]).T


def centres(name, tag):
    rows = [line.split() for line in open(name) if line.startswith(tag + " ")]
    return np.array([[float(r[2]), float(r[3])] for r in rows]).T


def picture(k, out):
    time = k * 0.01
    u = min(max((time - 1.42) / 0.28, 0), 1)
    half = 75 * (30 / 75) ** (u * u * (3 - 2 * u))
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor="black")
    for c, folder in enumerate(RUNS):
        time, gas, rest = movie.read(Path(folder) / f"snap-{k:04d}.bin")
        stars = rest[rest[:, 4] > 0]
        fresh = stars[(stars[:, 4] == 3) & (time - stars[:, 5] < 0.02)]
        for r, (p, size, limits, colours, name) in enumerate((
                (gas, 0.5 * (gas[:, 3] / gas[:, 4]) ** (1 / 3), (0.1, 300), "inferno", "gas"),
                (stars, np.full(len(stars), 0.1), (0.3, 3000), "bone", "stars"))):
            a = place(f, 40 + c * (S + GAP), 42 + (1 - r) * (S + GAP), S, S, facecolor="black")
            image = movie.deposit(p[:, 0], p[:, 1], p[:, 3], size, half)
            a.imshow(np.maximum(image, limits[0]), norm=LogNorm(*limits), cmap=colours, origin="lower", extent=[-half, half] * 2,
                     interpolation="bilinear")
            if r:
                a.plot(fresh[:, 0], fresh[:, 1], ".", color="#5fb4ff", ms=(2.2, 1.4)[c], alpha=0.8)
            a.set(xlim=(-half, half), ylim=(-half, half), xticks=[], yticks=[])
            a.spines[:].set_color("#2b2b2b")
            a.text(0.03, 0.965, f"{NAMES[c]}: {name}", transform=a.transAxes, va="top", color="white", fontsize=16)
            if not r and not c:
                a.plot([-0.93 * half, -0.93 * half + 20], [-0.92 * half] * 2, color="white", lw=2)
                a.text(-0.93 * half + 10, -0.9 * half, "20 kpc", color="white", ha="center", va="bottom", fontsize=13)
    write(f, 1100, 1000, "Two galaxies merge", 27, color="white")
    write(f, 1880, 1000, f"{time:.2f} billion years", 27, color="white", ha="right")
    write(f, 1100, 962, "The finer run has four times as many gas cells and stars", 14, color="#aaaaaa")
    write(f, 1100, 938, "Blue dots: stars younger than 20 million years", 14, color="#8cc8ff")
    plots = (("Distance between the centres (kpc)", GAPS, 125), ("New stars per year (suns)", RATES, 18), ("New stars, total (billion suns)", TOTALS, 15))
    for i, (name, lines, top) in enumerate(plots):
        a = place(f, 1140, 668 - i * 300, 740, 220, facecolor="black")
        for c, (x, y) in enumerate(lines):
            if c == 2:
                a.plot(x, y, color="#8a8a8a", lw=1.5)
                continue
            q = x <= time + 1e-6
            a.plot(x[q], y[q], color=COLOURS[c], lw=2.4)
            if q.any():
                a.plot(x[q][-1], y[q][-1], "o", color=COLOURS[c], ms=6)
        a.set(xlim=(0, 2.52), ylim=(0, top))
        a.set_title(name, loc="left", color="white", fontsize=16)
        if i == 0:
            for x, text, colour in ((0.63, "standard", COLOURS[0]), (0.78, "finer", COLOURS[1])):
                a.text(x, 1.04, text, transform=a.transAxes, color=colour, fontsize=14)
        if i == 1:
            a.text(1, 1.04, "grey: two galaxies, each alone", transform=a.transAxes, color="#aaaaaa", fontsize=13, ha="right")
        a.tick_params(colors="#aaaaaa", labelsize=12)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#666666")
        a.grid(axis="y", color="#222222")
    write(f, 1880, 14, "billion years", 13, color="#aaaaaa", ha="right")
    f.savefig(out, facecolor="black")
    plt.close(f)


if __name__ == "__main__":
    RUNS = sys.argv[1:3]
    alone = history(sys.argv[3])
    both = [history(r) for r in RUNS]
    RATES = [(h[0], h[1]) for h in both] + [(alone[0], 2 * alone[1])]
    TOTALS = [(h[0], 10 * h[2]) for h in both] + [(alone[0], 20 * alone[2])]
    GAPS = [centres(sys.argv[4], tag) for tag in "SF"]
    if len(sys.argv) > 6:
        picture(int(sys.argv[6]), sys.argv[7])
    else:
        film(sys.argv[5], picture, range(251), 12, 1, 3)
