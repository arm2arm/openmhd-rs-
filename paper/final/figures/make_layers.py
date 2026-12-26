"""Plot the measured dust layers. Run from paper/final with python3 figures/make_layers.py.

With --snapshots RUNS, rebuild data/dust-sides.npz from the t=200 snapshots in e, f, d and g first.
"""

import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER.parents[1] / "benchmarks/discs/dust-layers"))
import layers
from check import FOUR, measurements
from profiles import common_factor, ratio, resolved

SIDES = PAPER / "data/dust-sides.npz"
WIDTH = 20.0


def side(cells):
    """Mean dust density along y. Spread the dust over each cell's equivalent cube."""
    nx, nz, step = 200, 60, 0.1
    x, z = cells[:, 0], cells[:, 2]
    volume = cells[:, 3] / cells[:, 4]
    size, dust = np.cbrt(volume), cells[:, 9] * volume
    grid = np.zeros((nz, nx))
    offsets = (np.arange(4) + 0.5) / 4 - 0.5
    for a in offsets:
        for b in offsets:
            i = ((x + a * size) % WIDTH / step).astype(int) % nx
            k = np.clip(((z + b * size) / step).astype(int), 0, nz - 1)
            np.add.at(grid, (k, i), dust / 16)
    np.testing.assert_allclose(grid.sum(), dust.sum(), rtol=1e-12)
    return grid / step**2 / WIDTH


def extract(folder):
    maps = {}
    for name in FOUR:
        time, cells = layers.picture(folder / name / "snap-0100.bin")
        if abs(time - 200) > 0.01:
            raise ValueError(f"{name}: wrong snapshot time {time}")
        maps[name] = side(cells)
    np.savez_compressed(SIDES, **maps)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots", type=Path)
    args = parser.parse_args()
    if args.snapshots:
        extract(args.snapshots)
    data, gas = measurements()
    rows = {n: data[n, 100] for n in FOUR}
    factor = common_factor(rows.values())
    plt.rcParams.update({"font.size": 9, "axes.titlesize": 9, "axes.titlelocation": "left"})
    f = plt.figure(figsize=(7.35, 3.9), layout="constrained")
    left, right = f.subfigures(1, 2, width_ratios=(1.35, 1))
    axes = left.subplots(4, 1, sharex=True)
    with np.load(SIDES) as maps:
        for a, (name, row) in zip(axes, rows.items()):
            im = a.imshow(np.maximum(maps[name], 1e-6), origin="lower", extent=(0, WIDTH, -3, 3),
                          norm=LogNorm(1e-5, 3e-2), cmap="viridis", aspect="auto")
            a.set(ylabel="$z$", ylim=(-2, 2), yticks=(-1, 0, 1))
            a.set_title(f"Run {name.upper()}, initial St = {row['stokes']:g}", pad=3)
    axes[-1].set_xlabel("$x$")
    left.colorbar(im, ax=axes, fraction=0.045, pad=0.03, label="Mean dust density along $y$", extend="both")

    a = right.subplots()
    for name, row in rows.items():
        x, y = row["stopping"], row["ratio"]
        y_fit = ratio(gas[name], factor * x)
        a.plot([x, x], [y, y_fit], color="0.55", lw=1.1)
        a.plot(x, y, "o", ms=6, mec="#195f98", mfc="#195f98" if resolved(row) else "white", mew=1.3)
        a.plot(x, y_fit, "_", color="#ce5315", ms=11, mew=2)
        a.annotate(name.upper(), (x, max(y, y_fit)), textcoords="offset points", xytext=(0, 8), ha="center")
    a.plot([], [], "o", color="#195f98", ms=6, label="Measured")
    a.plot([], [], "o", mec="#195f98", mfc="white", mew=1.3, ms=6, label="Unresolved")
    a.plot([], [], "_", color="#ce5315", ms=11, mew=2, label=rf"Eq. 12, $\alpha_z={1 / (factor - 1):.3f}$")
    a.set(xscale="log", xlim=(0.005, 1.5), ylim=(0, 1), xlabel=r"Midplane Stokes number $\Omega t_s$",
          title="Dust height / gas height")
    a.spines[["top", "right"]].set_visible(False)
    a.grid(axis="y", alpha=0.18)
    a.legend(frameon=False, fontsize=8, loc="upper right")
    f.savefig(PAPER / "figures/v19_dust_layers.png", dpi=250)


if __name__ == "__main__":
    main()
