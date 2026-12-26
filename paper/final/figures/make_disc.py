"""The disc figures: `make_disc.py MAPS.npz HISTORIES OUT_PREFIX`, with the folders a, b, c and d in HISTORIES, and a-long and c-long for the continued runs."""
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

WIDTH = 20
plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.titlelocation": "left"})


def maps(path, out):
    m = np.load(path)
    rows = [("g", "e", "Gas", "magma", (0.12, 6), (3e-3, 5)), ("d", "f", "Dust", "viridis", (6e-4, 0.08), (3e-5, 0.08))]
    f, ax = plt.subplots(2, 2, figsize=(7.2, 4.2), height_ratios=(1, 0.24), layout="constrained")
    for i, (above, side, name, colours, n1, n2) in enumerate(rows):
        im = ax[0, i].imshow(np.maximum(m[above].T, n1[0] / 2), origin="lower", extent=(0, WIDTH, 0, WIDTH), norm=LogNorm(*n1), cmap=colours)
        f.colorbar(im, ax=ax[0, i], fraction=0.046, pad=0.02, label="mass per area")
        ax[0, i].set(title=f"{name}, from above", ylabel="$y$" if i == 0 else "", xticklabels=[])
        ax[1, i].imshow(np.maximum(m[side].T, n2[0] / 2), origin="lower", extent=(0, WIDTH, -2.4, 2.4), norm=LogNorm(*n2), cmap=colours)
        ax[1, i].set(title=f"{name}, from the side", xlabel="$x$", ylabel="$z$" if i == 0 else "")
    f.savefig(out, dpi=200)


def curves(folder, out):
    runs = [("a", "A, $\\beta=10$", "#2a78d6"), ("c", "C, $\\beta=20$", "#eb6834"), ("d", "D, with dust", "#1baf7a"),
            ("b", "B, finer", "#873eb4")]
    f, ax = plt.subplots(1, 3, figsize=(7.2, 2.3), layout="constrained")
    for name, label, colour in runs:
        path = Path(folder) / f"{name}-long" / "history.tsv"
        path = path if path.exists() else Path(folder) / name / "history.tsv"
        if not path.exists():
            archived = name + ("-long" if name in ("a", "c") else "")
            path = Path(folder) / f"{archived}.tsv.gz"
        r = np.genfromtxt(path, names=True, delimiter="\t")
        # A restart can repeat the last output time. Use the same rule as the reducer.
        if np.any(np.diff(r["time"]) < 0):
            raise ValueError(f"{path} has out-of-order samples")
        r = r[np.r_[np.diff(r["time"]) > 0, True]]
        t = r["time"] / (2 * np.pi)
        # Means over three orbits, because the stress oscillates.
        n = 189
        mean = lambda y: np.convolve(y, np.ones(n) / n, "valid")
        ax[0].plot(mean(t), mean(r["reynolds"] + r["gravity"]) / mean(r["pressure"]), color=colour, lw=1.3, label=label)
        ax[1].plot(t, r["sound"], color=colour, lw=1.3)
        if name == "d":
            ax[2].plot(t, r["height"], color="#8a8a86", lw=1.3, label="gas")
            ax[2].plot(t, r["dust_height"], color=colour, lw=1.3, label="dust")
    for y, colour in ((0.1, runs[0][2]), (0.05, runs[1][2])):
        ax[0].axhline(y, color=colour, lw=0.8, ls=":")
    # The longer windows of Amendment 1, from t = 100 to 200 and to 300.
    for y, end, colour in ((0.28, 200, runs[0][2]), (0.265, 300, runs[1][2])):
        ax[0].plot([100 / (2 * np.pi), end / (2 * np.pi)], [y, y], color=colour, lw=3, solid_capstyle="butt")
    ax[0].set(title="Stress over pressure", ylim=(0, 0.3))
    ax[1].set(title="Speed of sound", ylim=(0, 2))
    ax[2].set(title="Height of the layers, run D", ylim=(0, 1.25))
    for a in ax:
        a.set_xlabel("orbits")
        a.spines[["top", "right"]].set_visible(False)
    ax[1].legend(*ax[0].get_legend_handles_labels(), loc="upper right", frameon=False, fontsize=7)
    ax[2].legend(frameon=False, fontsize=7.5)
    f.savefig(out)


if __name__ == "__main__":
    maps(sys.argv[1], f"{sys.argv[3]}_maps.png")
    curves(sys.argv[2], f"{sys.argv[3]}_curves.pdf")
