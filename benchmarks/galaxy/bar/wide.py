#!/usr/bin/env python3
"""The movie of pair.py for a full HD screen (1920 × 1080): galaxies on the left, orbits on the right, curves below.

    wide.py FRAMES PATHS.npz [FIRST LAST] -- TITLE RUN BAR.tsv ORBITS_PREFIX TITLE RUN BAR.tsv ORBITS_PREFIX

PATHS.npz comes from `pair.py paths`.
"""
import multiprocessing as mp
import os
import sys

import movie
import numpy as np
import orbits as o
from matplotlib.colors import LogNorm
from pair import KINDS

plt = movie.plt
BACK, SOFT, FAINT, COLOURS, HALF = movie.BACK, movie.SOFT, movie.FAINT, movie.COLOURS, movie.HALF
movie.HIGH = 5.0
W, H = 1920, 1080
LEFT, SIDE, GAP = 50, 392, 4
ROWS = (622, 224)  # lower edges of the two galaxies


def place(f, x, y, wide, tall, **more):
    return f.add_axes([x / W, y / H, wide / W, tall / H], **more)


def write(f, x, y, text, size, **more):
    return f.text(x / W, y / H, text, fontsize=size, **{"color": "white", **more})


def galaxy(f, run, number, bottom):
    time, maps, hole = run.maps(min(number, len(run.table) - 1))
    small = (SIDE - GAP) / 2
    for k, (image, name) in enumerate(zip(maps, ("Stars from above", "Stars edge-on", "Gas from above", "Gas edge-on"))):
        gas, edge = k >= 2, k % 2
        x = LEFT + (SIDE + GAP) * (2 if edge else k // 2)
        a = place(f, x, bottom + (small + GAP if edge and not gas else 0), SIDE, small if edge else SIDE, facecolor="black")
        top = movie.HIGH if edge else HALF
        a.imshow(np.maximum(image, 1e-9), origin="lower", extent=(-HALF, HALF, -top, top), aspect="auto", interpolation="bicubic",
                 norm=LogNorm(0.3, 3e2) if gas else LogNorm(3, 5e3), cmap="inferno" if gas else "bone")
        limit = HALF * small / SIDE if edge else HALF
        a.set(xticks=[], yticks=[], xlim=(-HALF, HALF), ylim=(-limit, limit))
        a.spines[:].set_color(FAINT)
        a.text(0.025, 0.94 if edge else 0.97, name, transform=a.transAxes, va="top", color="white", fontsize=12.5)
        if k == 0:
            a.plot([-9.2, -4.2], [-9.1] * 2, color="white", lw=2)
            a.text(-6.7, -8.9, "5 kpc", color="white", ha="center", va="bottom", fontsize=11.5)
        if len(hole):
            a.plot(hole[:, 0], hole[:, 2 if edge else 1], "o", mfc="none", mec="white", ms=10, mew=1.4)
    return time


def orbit(f, x, y, kind, number, shares):
    """One type: the path of a real star, its name, and its share in both galaxies."""
    name, what, k = kind
    side = 138
    a = place(f, x, y, side, side, facecolor="#0b0f17")
    a.set(xticks=[], yticks=[])
    a.spines[:].set_color(FAINT)
    known = list(PATHS["classes"])
    if k in known:
        path = PATHS["path"][:600, known.index(k)]
        size = 1.12 * np.abs(path).max()
        now = (number * 10) % 600
        tail = path[max(0, now - 60) : now + 1]
        a.plot(path[:, 0], path[:, 1], color="#7f8a99", lw=0.8)
        a.plot(tail[:, 0], tail[:, 1], color="white", lw=2)
        a.plot(*tail[-1], "o", color="white", ms=6)
        a.set(xlim=(-size, size), ylim=(-size, size))
    else:
        a.text(0.5, 0.5, "no star", transform=a.transAxes, color=SOFT, fontsize=12, ha="center", va="center")
    x += side + 12
    write(f, x, y + side - 20, name, 15)
    write(f, x, y + side - 42, what, 11, color=SOFT)
    b = place(f, x, y + 8, 160, 70, facecolor=BACK)
    b.set(xlim=(0, 75), ylim=(1.5, -0.5), xticks=[], yticks=[])
    b.spines[:].set_visible(False)
    for c, share in enumerate(shares):
        b.barh(c, share[k], 0.72, color=COLOURS[c])
        b.text(share[k] + 2, c, f"{share[k]:.1f}%", va="center", color="white", fontsize=13)


def curves(f, number):
    last = max(run.table["gyr"][-1] for run in RUNS)
    wide, gap = 420, 45
    for k, (name, limit) in enumerate((("Stars on bar orbits (%)", 45), ("Strength of the bar", 0.7), ("Rotation of the bar (km/s per kpc)", 55),
                                       ("New stars (suns per year)", 4))):
        a = place(f, 86 + k * (wide + gap), 44, wide, 122, facecolor=BACK)
        for c, run in enumerate(RUNS):
            t = run.table[: number + 1]
            if k == 0:
                past = sorted(n for n in run.orbits if n <= number)
                at, y = [n / 100 for n in past], [run.shares(n)[0][1:5].sum() for n in past]
            elif k == 1:
                at, y = t["gyr"], t["strength"]
            elif k == 2:
                at, y = t["gyr"], np.where(t["strength"] > 0.2, t["speed"] * t["sense"], np.nan)
            else:
                use = run.sfr[0] <= t["gyr"][-1]
                at, y = run.sfr[0][use], movie.gaussian_filter(run.sfr[1], 2)[use]
            a.plot(at, y, color=COLOURS[c], lw=2.2)
        a.set(xlim=(0, last), ylim=(0, limit), xticks=range(int(last + 0.01) + 1))
        a.set_title(name, loc="left", color="white", fontsize=13, pad=5)
        a.tick_params(colors=SOFT, labelsize=11)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#555555")
        a.grid(axis="y", color=FAINT)
    write(f, 1901, 6, "billion years", 11.5, color=SOFT, ha="right")


def frame(number):
    f = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=BACK)
    for c, run in enumerate(RUNS):
        write(f, 26, ROWS[c] + SIDE / 2, TITLES[c], 19, color=COLOURS[c], rotation=90, ha="center", va="center")
        time = galaxy(f, run, number, ROWS[c])
    write(f, LEFT, 1034, "A galaxy with a bar, without and with a black hole", 24)
    write(f, 1901, 1034, f"{time:.2f} billion years", 24, ha="right")
    x = LEFT + 3 * SIDE + 2 * GAP + 28
    write(f, x, 988, "Which orbits do the stars follow?", 18)
    write(f, x, 966, "Path of a real star, turning with the bar, and share of the disk stars", 11.5, color=SOFT)
    shares = [run.shares(number)[0] for run in RUNS]
    for i, kind in enumerate(KINDS):
        orbit(f, x + (i % 2) * 324, 808 - (i // 2) * 146, kind, number, shares)
    curves(f, number)
    f.savefig(f"{OUT}/{number:04d}.png", facecolor=BACK)
    plt.close(f)


if __name__ == "__main__":
    np.seterr(all="ignore")
    split = sys.argv.index("--")
    OUT, stars, *span = sys.argv[1:split]
    PATHS = dict(np.load(stars))
    rest = [sys.argv[split + 1 :][i : i + 4] for i in (0, 4)]
    TITLES = [r[0] for r in rest]
    RUNS = [movie.Run(*r) for r in rest]
    count = min(len(run.table) for run in RUNS)
    first, last = (int(q) for q in span) if span else (0, count - 1)
    os.makedirs(OUT, exist_ok=True)
    with mp.get_context("fork").Pool(o.CORES) as pool:
        pool.map(frame, range(first, min(last, count - 1) + 1), chunksize=1)
    print(f"{OUT}: pictures {first} to {min(last, count - 1)}")
