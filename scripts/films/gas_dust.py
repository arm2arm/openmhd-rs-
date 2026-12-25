"""Gas and dust in a cooling disc.

    gas_dust.py MAPS history.tsv OUT.mp4 [FRAME PICTURE.png]

MAPS/0000.npz … hold the column densities g, d (from above) and e, f (from the side) and the time t of one snapshot.
"""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from common import film, place, write
from matplotlib.colors import LogNorm

BACK, SOFT, W = "#101014", "#aaaaaa", 20
S, SIDE = 640, 154
KINDS = (("g", "e", "Gas", "magma", (0.12, 6), (3e-3, 5)), ("d", "f", "Dust", "viridis", (6e-4, 0.08), (3e-5, 0.08)))


def axes(a):
    a.tick_params(colors="#999999", labelsize=12)
    a.spines[:].set_color("#555555")


def picture(k, out):
    m = np.load(MAPS[k])
    t = float(m["t"]) / 2 / np.pi
    f = plt.figure(figsize=(19.2, 10.8), dpi=100, facecolor=BACK)
    for i, (above, side, name, colours, n1, n2) in enumerate(KINDS):
        x = 80 + i * 740
        a = place(f, x, 336, S, S)
        image = a.imshow(np.maximum(m[above].T, n1[0] * 0.5), origin="lower", extent=(0, W, 0, W), norm=LogNorm(*n1), cmap=colours,
                         interpolation="bilinear")
        a.set_title(f"{name}, seen from above", fontsize=16, loc="left", color="white")
        a.set(xticks=range(0, 21, 5), yticks=range(0, 21, 5), xticklabels=[])
        axes(a)
        if i == 0:
            a.set_ylabel("along the orbit", color="#bbbbbb", fontsize=13)
        else:
            a.set_yticklabels([])
        bar = f.colorbar(image, cax=place(f, x + S + 6, 336, 14, S))
        bar.set_ticks((0.2, 0.5, 1, 2, 5) if i == 0 else (0.001, 0.003, 0.01, 0.03), labels=("0.2", "0.5", "1", "2", "5") if i == 0 else ("0.001", "0.003", "0.01", "0.03"))
        bar.ax.minorticks_off()
        bar.ax.tick_params(which="both", labelsize=11, colors="#999999")
        a = place(f, x, 74, S, SIDE)
        a.imshow(np.maximum(m[side].T, n2[0] * 0.5), origin="lower", extent=(0, W, -2.4, 2.4), norm=LogNorm(*n2), cmap=colours,
                 interpolation="bilinear", aspect="auto")
        a.set_title(f"{name}, seen from the side", fontsize=16, loc="left", color="white")
        a.set_xlabel("away from the star", color="#bbbbbb", fontsize=13)
        a.set_xticks(range(0, 21, 5))
        axes(a)
        if i == 0:
            a.set_ylabel("height", color="#bbbbbb", fontsize=13)
    past = TIME <= t + 1e-6
    stress = (ROWS["reynolds"] + ROWS["gravity"]) / ROWS["pressure"]
    for i, (title, lines, span) in enumerate((
            ("Thickness of the layers", ((ROWS["height"], "#f0805a", "gas"), (ROWS["dust_height"], "#4fc3a1", "dust")), (0, 1.25)),
            ("Stress over pressure", ((stress, "#8ab8e8", None),), (-0.1, 0.4)))):
        a = place(f, 1590, (596, 74)[i], 290, 380, facecolor=BACK)
        for y, colour, label in lines:
            a.plot(TIME, y, color=colour, lw=1, alpha=0.25)
            a.plot(TIME[past], y[past], color=colour, lw=2.2)
            if label:
                a.text(TIME[-1] * 0.99, y[-1] + 0.07, label, color="#cccccc", fontsize=13, ha="right")
        if i:
            a.axhline(0.1, color="#999999", lw=1.2, ls=":")
            a.text(0.98, 0.93, "dotted: balance", transform=a.transAxes, color=SOFT, fontsize=12, ha="right")
        a.set(xlim=(0, TIME[-1]), ylim=span)
        a.set_title(title, fontsize=16, loc="left", color="white")
        a.spines[["top", "right"]].set_visible(False)
        axes(a)
        a.set_xlabel("orbits", color="#bbbbbb", fontsize=13)
    write(f, 80, 1028, "Gas and dust in a cooling disc", 24, color="white")
    write(f, 1880, 1028, f"{t:.1f} orbits", 24, color="white", ha="right")
    write(f, 640, 1031, "Density per area, mean gas = 1, logarithmic colours", 13, color=SOFT)
    f.savefig(out, facecolor=BACK)
    plt.close(f)


if __name__ == "__main__":
    MAPS = sorted(Path(sys.argv[1]).glob("*.npz"))
    ROWS = np.genfromtxt(sys.argv[2], names=True, delimiter="\t")
    TIME = ROWS["time"] / 2 / np.pi
    if len(sys.argv) > 4:
        picture(int(sys.argv[4]), sys.argv[5])
    else:
        film(sys.argv[3], picture, range(len(MAPS)), 25, 0, 1, 24)
