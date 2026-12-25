#!/usr/bin/env python3
"""Frames of one or two galaxies in the frame of their bars, with the orbit classes.

    movie.py FRAMES [FIRST LAST] -- TITLE RUN BAR.tsv ORBITS_PREFIX [TITLE RUN BAR.tsv ORBITS_PREFIX]

The orbit file of picture N is ORBITS_PREFIX-N.npz. Each frame shows the newest one not later than the picture.
"""
import glob
import multiprocessing as mp
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm
from scipy.ndimage import gaussian_filter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import orbits as o

BACK, SOFT, FAINT = "#05070c", "#aab0ba", "#2a2f38"
COLOURS = ("#8ab8e8", "#ff9d4d")
HALF, HIGH, PIXELS = 10.0, 4.0, 300
# Rows of the orbit panel: heading, or name and the numbers of o.CLASSES.
ROWS = [("Bar", None), ("x1, along the bar", 1), ("box, through the centre", 4), ("x2, across the bar", 2), ("x4, against its rotation", 3),
        ("In step with the bar", None), ("4:1", 5), ("corotation", 6), ("outer Lindblad", 7),
        ("Disk", None), ("inside corotation", 8), ("outside corotation", 9), ("No fixed frequency", None), ("irregular", 0)]


class Run:
    def __init__(self, title, run, table, prefix):
        self.title, self.run = title, run
        self.table = np.genfromtxt(table, names=True, skip_header=1, delimiter="\t")
        t = self.table
        history = np.genfromtxt(f"{run}/history.tsv", names=True, delimiter="\t")
        self.sfr = history["gyr"], history["sfr"]
        # The bar lies along x. Before it is strong its angle jumps, so the frame then turns back at the first steady speed.
        strong = np.nonzero(t["strength"] < 0.2)[0]
        k = min(strong[-1] + 1 if len(strong) else 0, len(t) - 1)
        self.angle = t["angle"].copy()
        self.angle[:k] = t["angle"][k] + np.nan_to_num(t["speed"][k]) * o.GYR * (t["gyr"][:k] - t["gyr"][k])
        self.orbits = {int(re.search(r"-(\d+)\.npz$", f)[1]): f for f in glob.glob(f"{prefix}-*.npz")}

    def maps(self, number):
        time, xa, ma, x, v, kind, m = o.picture(self.run, number)
        cells = len(ma) - len(m)
        x, gas = (o.turn(q, -self.angle[number]) for q in (x, xa[:cells]))
        stars = np.isin(kind, (o.DISK, o.BULGE, o.YOUNG))
        out = []
        for q, w, blur in ((x[stars], m[stars], 1.2), (gas, ma[:cells], 3.0)):
            for axis, top in ((1, HALF), (2, HIGH)):
                bins = [int(PIXELS * top / HALF), PIXELS]
                h = np.histogram2d(q[:, axis], q[:, 0], bins, [[-top, top], [-HALF, HALF]], weights=w)[0]
                out.append(gaussian_filter(h, blur) * 1e10 / (2000 * HALF / PIXELS) ** 2)  # suns per square parsec
        return time, out, x[kind == o.HOLE]

    def shares(self, number):
        past = [n for n in self.orbits if n <= number]
        if not past:
            return None
        d = np.load(self.orbits[max(past)])
        return np.bincount(d["group"], minlength=len(o.CLASSES)) / len(d["group"]) * 100, d["banana"].mean() * 100, float(d["time"])


def frame(number):
    n = len(RUNS)
    f = plt.figure(figsize=(14.4, 9.6), dpi=100, facecolor=BACK)
    wide, left = 0.235, 0.035
    for c, run in enumerate(RUNS):
        time, maps, hole = run.maps(min(number, len(run.table) - 1))
        at, bottom = left + c * (wide + 0.008), 0.905
        f.text(at + wide / 2, bottom + 0.012, run.title, color=COLOURS[c] if n > 1 else "white", fontsize=14, ha="center")
        for k, (image, top) in enumerate(zip(maps, (HALF, HIGH, HALF, HIGH))):
            tall = wide * 1.5 * top / HALF * (1 if top == HALF else 0.75)
            shown = top if top == HALF else HIGH * 0.75
            tall = tall if top == HALF else wide * 1.5 * shown / HALF
            tall *= 0.88 if top == HALF else 1
            shown = shown * 0.88 if top == HALF else shown
            bottom -= tall + (0.004 if k else 0)
            a = f.add_axes([at, bottom, wide, tall])
            a.imshow(np.maximum(image, 1e-9), origin="lower", extent=(-HALF, HALF, -top, top), aspect="auto", interpolation="bilinear",
                     norm=LogNorm(3, 5e3) if k < 2 else LogNorm(0.3, 3e2), cmap="bone" if k < 2 else "inferno")
            a.set(xticks=[], yticks=[], xlim=(-HALF, HALF), ylim=(-shown, shown))
            a.spines[:].set_color(FAINT)
            a.text(0.02, 0.96, ("stars, from above", "stars, edge-on", "gas, from above", "gas, edge-on")[k], transform=a.transAxes, va="top", color="white", fontsize=10)
            if k == 0:
                a.plot([-9, -4], [-shown * 0.9] * 2, color="white", lw=2)
                a.text(-6.5, -shown * 0.86, "5 kpc", color="white", ha="center", va="bottom", fontsize=10)
            if len(hole):
                a.plot(hole[:, 0], hole[:, 1 if top == HALF else 2], "o", mfc="none", mec="white", ms=8, mew=1)
    f.text(left, 0.957, HEAD, color="white", fontsize=19)
    f.text(0.975, 0.957, f"{time:.2f} billion years", color="white", fontsize=19, ha="right")
    # Orbit classes
    x0 = left + n * (wide + 0.008) + 0.03
    f.text(x0, 0.905, "Which orbits do the stars follow?", color="white", fontsize=15)
    shares = [run.shares(number) for run in RUNS]
    a = f.add_axes([x0 + 0.175, 0.40, 0.975 - x0 - 0.175 - 0.045, 0.47], facecolor=BACK)
    a.set(xlim=(0, 60), ylim=(len(ROWS) - 0.4, -0.6), xticks=[], yticks=[])
    a.spines[:].set_visible(False)
    a.axvline(0, color="#555", lw=1)
    y = 0
    for name, k in ROWS:
        if k is None:
            total = [sum(s[0][j] for j in group(name)) for s in shares if s]
            a.text(-0.02, y + 0.1, name, transform=a.get_yaxis_transform(), ha="right", va="center", color="white", fontsize=12, weight="bold")
            a.text(1.0, y + 0.1, "   ".join(f"{t:.0f}%" for t in total), transform=a.get_yaxis_transform(), ha="left", va="center", color="white", fontsize=12, weight="bold")
        else:
            a.text(-0.02, y, name, transform=a.get_yaxis_transform(), ha="right", va="center", color=SOFT, fontsize=11)
            for c, s in enumerate(shares):
                if s:
                    h = 0.7 / n
                    b = y + (c - (n - 1) / 2) * h
                    a.barh(b, s[0][k], h * 0.85, color=COLOURS[c])
                    a.text(s[0][k] + 0.8, b, f"{s[0][k]:.1f}%", va="center", color=SOFT, fontsize=9.5)
        y += 1
    known = [s for s in shares if s]
    note = f"Share of disk stars within 15 kpc, measured at {known[0][2]:.1f} billion years.\n" + (
        "Banana-shaped seen from the side: " + ", ".join(f"{s[1]:.1f}%" for s in known) if known else "") if known else "Measured every 0.1 billion years."
    f.text(x0, 0.345, note, color=SOFT, fontsize=10.5, va="bottom", linespacing=1.5)
    # Curves
    last = max(run.table["gyr"][-1] for run in RUNS)
    each = (0.975 - x0 - 0.075) / 2
    for k, (name, limit) in enumerate((("Strength of the bar, A₂", 0.8), ("Its rotation, km/s per kpc", 60))):
        a = f.add_axes([x0 + 0.025 + k * (each + 0.05), 0.075, each, 0.205], facecolor=BACK)
        for c, run in enumerate(RUNS):
            t = run.table[: number + 1]
            y = t["strength"] if k == 0 else np.where(t["strength"] > 0.2, t["speed"] * t["sense"], np.nan)
            a.plot(t["gyr"], y, color=COLOURS[c], lw=2)
        a.set(xlim=(0, last), ylim=(0, limit))
        a.set_title(name, loc="left", color="white", fontsize=12)
        a.set_xlabel("Billion years", color=SOFT)
        a.tick_params(colors=SOFT, labelsize=10)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#555")
        a.grid(axis="y", color=FAINT)
    f.savefig(f"{OUT}/{number:04d}.png", facecolor=BACK)
    plt.close(f)


def group(name):
    out, on = [], False
    for title, k in ROWS:
        if k is None:
            on = title == name
        elif on:
            out.append(k)
    return out


if __name__ == "__main__":
    np.seterr(all="ignore")
    split = sys.argv.index("--")
    OUT, *span = sys.argv[1:split]
    rest = sys.argv[split + 1 :]
    RUNS = [Run(*rest[i : i + 4]) for i in range(0, len(rest), 4)]
    HEAD = "A bar forms. The view turns with it."
    count = max(len(run.table) for run in RUNS)
    first, last = (int(q) for q in span) if span else (0, count - 1)
    os.makedirs(OUT, exist_ok=True)
    with mp.get_context("fork").Pool(o.CORES) as pool:
        pool.map(frame, range(first, min(last, count - 1) + 1), chunksize=1)
    print(f"{OUT}: pictures {first} to {min(last, count - 1)}")
