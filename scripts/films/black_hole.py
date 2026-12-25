"""One disk galaxy without and with a black hole.

    black_hole.py WITHOUT.npz WITH.npz without.tsv with.tsv OUT.mp4 [FRAME PICTURE.png]

The npz files hold the maps of gas and central temperature (from above and edge-on), the young stars and the hole.
"""
import csv
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from common import film, place, write
from matplotlib.colors import LogNorm

BACK, SOFT, COLOURS = "#05070c", "#aaaaaa", ("#8ab8e8", "#ff9d4d")
S, EDGE = 440, 220


def history(name):
    rows = list(csv.DictReader(open(name), delimiter="\t"))
    return {k: np.array([float(r[k]) for r in rows]) for k in ("gyr", "sfr", "hole_mass")}


def smooth(y):
    return np.array([y[max(0, i - 3) : i + 1].mean() for i in range(len(y))])


def picture(i, out):
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=BACK)
    for c, maps in enumerate(MAPS):
        for r, (above, side, half) in enumerate((("gas", "edge", 9), ("core", "coreside", 1.5))):
            x = 50 + c * (S + 6) + r * (2 * S + 48)
            for v, key in enumerate((above, side)):
                tall = EDGE if v else S
                high = half / 2 if v else half
                a = place(f, x, 254 if v else 254 + EDGE + 6, S, tall, facecolor="black")
                image = maps[key][i].T
                if r == 0:
                    a.imshow(np.maximum(image, 1e-9), origin="lower", extent=(-half, half, -high, high), aspect="auto", cmap="inferno",
                             norm=LogNorm(1e-4, 1e-1 if v else 3e-2), interpolation="bilinear")
                    young = maps["young"][i]
                    young = young[np.abs(young).max(1) < 9]
                    a.plot(young[:, 0], young[:, 1 + v], ".", color="#7cc4ff", ms=1.6, alpha=0.55)
                else:
                    heat = a.imshow(image, origin="lower", extent=(-half, half, -high, high), aspect="auto", cmap="magma", vmin=4, vmax=7.5,
                                    interpolation="bilinear")
                a.set(xlim=(-half, half), ylim=(-high, high), xticks=[], yticks=[])
                a.spines[:].set_color("#333333")
                if c and r:
                    hole = maps["hole"][i]
                    a.plot(hole[0], hole[1 + v], "o", mfc="none", mec="white", ms=14, mew=1.6)
                a.text(0.03, 0.95 if v else 0.97, ("from above", "edge-on")[v], transform=a.transAxes, va="top", color="white", fontsize=13)
                if v == 0:
                    bar = 0.5 if r else 5
                    a.plot([-0.9 * half, -0.9 * half + bar], [-0.9 * half] * 2, color="white", lw=2)
                    a.text(-0.9 * half + bar / 2, -0.87 * half, f"{bar} kpc", color="white", ha="center", va="bottom", fontsize=13)
                    a.set_title(("Without a black hole", "With a black hole")[c], color=COLOURS[c], fontsize=16)
    write(f, 50, 1030, "One disk galaxy, without and with a black hole", 24, color="white")
    write(f, 1870, 1030, f"{1000 * MAPS[0]['time'][i]:.0f} million years", 24, color="white", ha="right")
    write(f, 50, 980, "Gas", 18, color="white")
    write(f, 110, 981, "Blue dots: stars younger than 20 million years", 13, color=SOFT)
    write(f, 978, 980, "Temperature in the centre", 18, color="white")
    write(f, 1322, 981, "Six times closer. The circle marks the black hole.", 13, color=SOFT)
    bar = f.colorbar(heat, cax=place(f, 1424, 236, S, 10), orientation="horizontal", extend="both")
    bar.set_ticks([4, 5, 6, 7], labels=["10⁴ K", "10⁵ K", "10⁶ K", "10⁷ K"])
    bar.ax.tick_params(colors="#999999", labelsize=12)
    bar.outline.set_visible(False)
    now, end = MAPS[0]["time"][i], 1000 * MAPS[0]["time"][COUNT - 1]
    mass = 1e4 * PAST[1]["hole_mass"]
    for k, (title, x) in enumerate((("New stars per year (suns)", 100), ("Mass of the black hole (million suns)", 1028))):
        a = place(f, x, 52, 840 - k * 10, 125, facecolor=BACK)
        for c, h in enumerate(PAST):
            if k and not c:
                continue
            use = (h["gyr"] <= now + 1e-9) & (h["gyr"] > 0)
            a.plot(1000 * h["gyr"][use], (mass if k else smooth(h["sfr"]))[use], color=COLOURS[c], lw=2.4)
        a.set(xlim=(0, end), ylim=(mass[0] * 0.999, mass.max() * 1.001) if k else (0, max(smooth(h["sfr"])[3:].max() for h in PAST) * 1.05))
        a.set_title(title, loc="left", color="white", fontsize=16)
        a.ticklabel_format(useOffset=False)
        a.tick_params(colors="#999999", labelsize=12)
        a.spines[["top", "right"]].set_visible(False)
        a.spines[["left", "bottom"]].set_color("#555555")
        a.grid(axis="y", color="#222222")
    write(f, 1858, 8, "million years", 13, color=SOFT, ha="right")
    f.savefig(out, facecolor=BACK)
    plt.close(f)


if __name__ == "__main__":
    MAPS = [dict(np.load(name)) for name in sys.argv[1:3]]
    PAST = [history(name) for name in sys.argv[3:5]]
    COUNT = min(len(m["time"]) for m in MAPS)
    if len(sys.argv) > 6:
        picture(int(sys.argv[6]) % COUNT, sys.argv[7])
    else:
        film(sys.argv[5], picture, range(COUNT), 7, 0.5, 1.5)
