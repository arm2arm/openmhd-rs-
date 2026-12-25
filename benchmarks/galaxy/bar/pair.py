#!/usr/bin/env python3
"""A movie of two galaxies, one in each row, in the frame of their bars, and the types of their orbits below.

    pair.py paths RUN BAR.tsv PICTURE ORBITS.npz OUT.npz [SOFTENING]
    pair.py movie FRAMES PATHS.npz [FIRST LAST] -- TITLE RUN BAR.tsv ORBITS_PREFIX TITLE RUN BAR.tsv ORBITS_PREFIX

`paths` follows one real star of each class through the frozen galaxy. A RUN of `-` leaves its row empty and shows TITLE there.
"""
import multiprocessing as mp
import os
import sys

import movie
import numpy as np
import orbits as o
from matplotlib.colors import LogNorm

plt = movie.plt
movie.HIGH = 4.5  # the edge-on pictures here are taller
BACK, SOFT, FAINT, COLOURS, HALF, HIGH = movie.BACK, movie.SOFT, movie.FAINT, movie.COLOURS, movie.HALF, movie.HIGH
# Name, what it does, number in o.CLASSES
KINDS = [("x1", "along the bar", 1), ("box", "through the centre", 4), ("x2", "across the bar", 2), ("x4", "against its rotation", 3),
         ("4:1", "in step", 5), ("corotation", "in step", 6), ("outer Lindblad", "in step", 7),
         ("disk", "inside corotation", 8), ("disk", "outside corotation", 9), ("irregular", "no fixed frequency", 0)]
STEP, EVERY = 0.00025 * o.GYR, 4  # as in o.survey, so a point every 0.001 Gyr


def paths(run, table, number, found, out, softening=0.15):
    rows = np.genfromtxt(table, names=True, skip_header=1, delimiter="\t")
    row = rows[rows["picture"] == number][0]
    _, xa, ma, x, v, kind, m = o.picture(run, number)
    flip = np.array([1, row["sense"], 1])
    xa, x, v = (o.turn(q * flip, -row["angle"] * row["sense"]) for q in (xa, x, v))
    field = o.Matter(xa, ma, softening)
    d = np.load(found)
    # The same stars in the same order as in o.orbits.
    disk = np.nonzero(np.isin(kind, (o.DISK, o.YOUNG)) & (np.hypot(x[:, 0], x[:, 1]) < 15) & (np.abs(x[:, 2]) < 15))[0]
    pick = np.random.default_rng(number).choice(disk, len(d["group"]), replace=False, p=m[disk] / m[disk].sum())
    assert np.array_equal(x[pick], d["start"])
    names, stars = [], []
    for _, _, k in KINDS:
        own = np.nonzero((d["group"] == k) & (d["error"] < 1e-3))[0]
        if len(own):
            # The star closest to the middle of its class in size and shape.
            q = np.stack([np.log(d["wide"][own]), np.log(d["tall"][own]), np.log(d["high"][own] + 0.05)], 1)
            names.append(k)
            stars.append(own[np.argmin((((q - np.median(q, 0)) / (q.std(0) + 1e-9)) ** 2).sum(1))])
    path, _, _ = o.follow(field, x[pick][stars], v[pick][stars], row["speed"] * row["sense"], 3 * o.GYR, STEP, EVERY)
    np.savez_compressed(out, path=path[..., :2].astype("f4"), classes=names, time=d["time"], corotation=d["corotation"])
    print(f"{out}: {[o.CLASSES[k] for k in names]}")


def picture(f, run, number, bottom, wide, tall):
    """One row: stars from above, gas from above, both edge-on."""
    if isinstance(run, str):
        a = f.add_axes([0.045, bottom, 3 * wide + 0.008, tall], facecolor="#0b0f17")
        a.set(xticks=[], yticks=[])
        a.spines[:].set_color(FAINT)
        a.text(0.5, 0.5, run, transform=a.transAxes, color=SOFT, fontsize=19, ha="center", va="center", linespacing=1.6)
        return None
    time, maps, hole = run.maps(min(number, len(run.table) - 1))
    shown = 0.88 * HALF
    names = "stars, from above", "stars, edge-on", "gas, from above", "gas, edge-on"
    for k, image in enumerate(maps):
        gas, edge = k >= 2, k % 2
        box = [0.045 + (wide + 0.004) * (2 if edge else k // 2), bottom, wide, tall]
        top = HIGH if edge else HALF
        limit = shown
        if edge:
            box[3] = (tall - 0.003) / 2
            box[1] += 0 if gas else box[3] + 0.003
            limit = shown / 2 * box[3] / (tall / 2)
        a = f.add_axes(box, facecolor="black")
        a.imshow(np.maximum(image, 1e-9), origin="lower", extent=(-HALF, HALF, -top, top), aspect="auto", interpolation="bilinear",
                 norm=LogNorm(0.3, 3e2) if gas else LogNorm(3, 5e3), cmap="inferno" if gas else "bone")
        a.set(xticks=[], yticks=[], xlim=(-HALF, HALF), ylim=(-limit, limit))
        a.spines[:].set_color(FAINT)
        a.text(0.02, 0.97 if not edge else 0.95, names[k], transform=a.transAxes, va="top", color="white", fontsize=12)
        if k == 0:
            a.plot([-9, -4], [-shown * 0.9] * 2, color="white", lw=2)
            a.text(-6.5, -shown * 0.87, "5 kpc", color="white", ha="center", va="bottom", fontsize=11)
        if len(hole):
            a.plot(hole[:, 0], hole[:, 2 if edge else 1], "o", mfc="none", mec="white", ms=9, mew=1.2)
    return time


def frame(number):
    f = plt.figure(figsize=(16, 15.4), dpi=100, facecolor=BACK)
    wide, tall = 0.312, 0.283
    times = []
    for c, run in enumerate(RUNS):
        bottom = 0.945 - tall - c * (tall + 0.006)
        title = TITLES[c]
        f.text(0.026, bottom + tall / 2, title, color=COLOURS[c], fontsize=19, rotation=90, ha="center", va="center")
        times.append(picture(f, run, number, bottom, wide, tall))
    real = [run for run in RUNS if not isinstance(run, str)]
    f.text(0.045, 0.957, "A galaxy forms a bar. The view turns with it.", color="white", fontsize=22)
    f.text(0.989, 0.957, f"{next(t for t in times if t is not None):.2f} billion years", color="white", fontsize=22, ha="right")

    # The types of the orbits: one path of each, and its share in both galaxies
    f.text(0.045, 0.346, "Which orbits do the stars follow?", color="white", fontsize=17)
    f.text(0.989, 0.346, "Paths of real stars seen from above, bar horizontal, 0.6 billion years. Bars: share of the disk stars, in %", color=SOFT, fontsize=11.5, ha="right")
    shares = [None if isinstance(run, str) else run.shares(number) for run in RUNS]
    each = (0.989 - 0.045) / len(KINDS)
    known = list(PATHS["classes"])
    for i, (name, what, k) in enumerate(KINDS):
        left = 0.045 + i * each
        side = each - 0.006
        a = f.add_axes([left, 0.236, side, side * 16 / 15.4], facecolor="#0b0f17")
        a.set(xticks=[], yticks=[])
        a.spines[:].set_color(FAINT)
        if k in known:
            y = PATHS["path"][:, known.index(k)]
            size = 1.12 * np.abs(y[:600]).max()
            a.plot(y[:600, 0], y[:600, 1], color="#7f8a99", lw=0.8)
            now = (number * 10) % 600
            tail = y[max(0, now - 60) : now + 1]
            a.plot(tail[:, 0], tail[:, 1], color="white", lw=1.8)
            a.plot(*tail[-1], "o", color="white", ms=5)
            a.set(xlim=(-size, size), ylim=(-size, size))
            unit = max(1, int(round(size / 2)))
            a.plot([-0.9 * size, -0.9 * size + unit], [-0.9 * size] * 2, color=SOFT, lw=1.5)
            a.text(-0.9 * size + unit * 1.15, -0.9 * size, f"{unit} kpc", color=SOFT, fontsize=8.5, va="center")
        else:
            a.text(0.5, 0.5, "no star", transform=a.transAxes, color=SOFT, fontsize=11, ha="center", va="center")
        middle = left + side / 2
        f.text(middle, 0.219, name, color="white", fontsize=13, ha="center")
        f.text(middle, 0.206, what, color=SOFT, fontsize=10, ha="center")
        b = f.add_axes([left, 0.160, side, 0.040], facecolor=BACK)
        b.set(xlim=(0, 72), ylim=(1.6, -0.6), xticks=[], yticks=[])
        b.spines[:].set_visible(False)
        for c, s in enumerate(shares):
            if s:
                b.barh(c, s[0][k], 0.72, color=COLOURS[c])
                b.text(s[0][k] + 2, c, f"{s[0][k]:.1f}", va="center", color="white", fontsize=11)

    # Curves
    last = max(run.table["gyr"][-1] for run in real)
    names = ("Stars on bar orbits (%)", 50), ("Strength of the bar, A₂", 0.8), ("Rotation of the bar (km/s per kpc)", 60), ("Star formation (suns per year)", 5)
    gap = 0.03
    width = (0.989 - 0.055 - 3 * gap) / 4
    for k, (name, limit) in enumerate(names):
        a = f.add_axes([0.055 + k * (width + gap), 0.035, width, 0.092], facecolor=BACK)
        for c, run in enumerate(RUNS):
            if isinstance(run, str):
                continue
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
            a.plot(at, y, color=COLOURS[c], lw=2)
        a.set(xlim=(0, last), ylim=(0, limit))
        a.set_title(name, loc="left", color="white", fontsize=12)
        a.tick_params(colors=SOFT, labelsize=10)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#555")
        a.grid(axis="y", color=FAINT)
    f.text(0.989, 0.008, "Billion years", color=SOFT, fontsize=10.5, ha="right")
    f.savefig(f"{OUT}/{number:04d}.png", facecolor=BACK)
    plt.close(f)


if __name__ == "__main__":
    np.seterr(all="ignore")
    if sys.argv[1] == "paths":
        run, table, number, found, out, *rest = sys.argv[2:]
        paths(run, table, int(number), found, out, *map(float, rest))
        sys.exit()
    split = sys.argv.index("--")
    OUT, stars, *span = sys.argv[2:split]
    PATHS = dict(np.load(stars))
    rest = [sys.argv[split + 1 :][i : i + 4] for i in (0, 4)]
    TITLES = [r[0] if r[1] != "-" else r[0].split("|")[0] for r in rest]
    RUNS = [movie.Run(*r) if r[1] != "-" else r[0].split("|")[1].replace("\\n", "\n") for r in rest]
    count = max(len(run.table) for run in RUNS if not isinstance(run, str))
    first, last = (int(q) for q in span) if span else (0, count - 1)
    os.makedirs(OUT, exist_ok=True)
    with mp.get_context("fork").Pool(o.CORES) as pool:
        pool.map(frame, range(first, min(last, count - 1) + 1), chunksize=1)
    print(f"{OUT}: pictures {first} to {min(last, count - 1)}")
