"""Plot measured fixed-grid fields in the transverse plane of the N=32 tube."""
import argparse
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from compare import HERE, ENERGY, VECTOR, source
from measure import SCALE, require, sha
from spatial import align, pixels, read_fields

N = 32
COUNT = 2*N**3
WIDTH = 2 / np.sqrt(5.)


def coupled_field(path, case, step):
    require(sha(path.read_bytes()) == case["archived_sha256"], "coupled archive")
    with gzip.open(path, "rb") as f:
        for line in f:
            if line.startswith(f"FRAME {step} ".encode()):
                break
        else:
            raise ValueError(f"missing step {step}")
        b = np.empty((COUNT, 3))
        for i in range(COUNT):
            row = f.readline().split()
            require(len(row) == 21 and row[0] == b"C" and int(row[1]) == i, "coupled owner")
            b[i] = row[14:17]
    return b


def load(states, coupled, short):
    case = json.loads(source("rectangular/full/full.json"))["cases"]["fixed-32"]
    label = "fixed-32" if short else "full-32"
    run = json.loads((HERE/"runs.json").read_bytes())["cases"][label]["progress"]
    fields = [a[:, 3:] for a in read_fields(states, run)]
    step = run["history"][-1]["step"]
    shift = step//64
    require(step == (128 if short else 2048), "endpoint")
    gas = coupled_field(coupled, case, step)
    other = next(x for x in case["history"] if x["step"] == step)
    aligned = [fields[0], align(fields[-1], N, shift), align(gas, N, shift)]
    ratios = [1., run["history"][-1][ENERGY], other[ENERGY]]
    old = json.loads(source("rectangular/through-32.json"))["cases"]["fixed-32"] if short else case
    for b, ratio, distance in zip(aligned, ratios, (0., run["history"][-1][VECTOR], old[VECTOR])):
        change = np.linalg.norm(b-aligned[0], axis=1).mean()/SCALE
        require(abs(change-distance) < 1e-11, "translation error")
        require(abs(np.sum(b*b)/np.sum(aligned[0]**2)-ratio) < 1e-11, "energy")
    return aligned, ratios, run["initial_energy_over_continuum"]


def transverse(b):
    # Average the N magnitudes along each line parallel to the tube axis.
    row, column = pixels(N)
    pixel = 2*N*row + column
    require(np.all(np.bincount(pixel) == N), "transverse coverage")
    return np.bincount(pixel, weights=np.linalg.norm(b, axis=1)/SCALE).reshape(N, 2*N)/N


def plot(fields, ratios, initial, short, dest):
    ink, muted, rule = "#152e42", "#415c70", "#dce7eb"
    plt.rcParams.update({"text.color": ink, "axes.labelcolor": muted,
                         "xtick.color": muted, "ytick.color": muted, "font.size": 10.5})
    fig = plt.figure(figsize=(12, 8.3))
    grid = fig.add_gridspec(2, 3, left=.08, right=.916, bottom=.155, top=.793,
                            hspace=.45, wspace=.16, height_ratios=(1.74, 1))
    time = "t = 1/16" if short else "t = 1"
    fig.text(.037, .935, "Magnetic field across the inclined tube", fontsize=20, weight="bold")
    fig.text(.037, .886, f"Fixed mesh    /    32 × 32 × 64 cells    /    {time}    /    "
             "Bulk translation removed from both endpoints", color=muted, fontsize=11.5)
    maps = [transverse(b) for b in fields]
    names = ["Initial curl", "Prescribed velocity", "Coupled MHD"]
    colors = ["#6d588d", "#be490e", "#047970"]
    vmax = max(1.05, np.ceil(max(a.max() for a in maps)*20)/20)
    axes = []
    for p, (name, data, ratio) in enumerate(zip(names, maps, ratios)):
        ax = fig.add_subplot(grid[0, p])
        axes.append(ax)
        layer = ax.imshow(data, extent=(-WIDTH/2, WIDTH/2, -.5, .5), origin="lower",
                          cmap="viridis", vmin=0., vmax=vmax, interpolation="nearest")
        ax.add_patch(plt.Circle((0., 0.), .3, fill=False, lw=1.1, ls=(0, (3, 3)),
                                color="white", alpha=.92))
        ax.set_title(name, loc="left", fontsize=12, weight="bold", pad=10)
        ax.text(.5, .04, f"{100*ratio:.3f}% of initial energy", ha="center",
                color="white", transform=ax.transAxes, fontsize=10)
        ax.set_xticks([-.4, -.2, 0., .2, .4])
        ax.set_yticks([-.4, -.2, 0., .2, .4])
        ax.set_xlabel("x′", labelpad=2)
        if p == 0:
            ax.set_ylabel("y′", rotation=0, labelpad=9)
        else:
            ax.set_yticklabels([])
        ax.tick_params(length=0, pad=5)
        for side in ax.spines.values():
            side.set_visible(False)
    box = axes[-1].get_position()
    colorbar = fig.colorbar(layer, cax=fig.add_axes([box.x1+.015, box.y0, .012, box.height]))
    colorbar.outline.set_visible(False)
    colorbar.ax.tick_params(length=0)
    colorbar.ax.set_title("|B| / Bₛ", fontsize=10, pad=12)
    radial = fig.add_subplot(grid[1, :])
    x = (np.arange(2*N)+.5-N)*WIDTH/(2*N)
    y = (np.arange(N)+.5-N/2)/N
    r = np.hypot(y[:, None], x).ravel()
    bins = np.arange(0., .51, .015625)
    count = np.histogram(r, bins=bins)[0]
    use = count > 0
    centers = np.histogram(r, bins=bins, weights=r)[0][use]/count[use]
    radial.plot([0, .3, .3, .48], [1, 1, 0, 0], ls="--", color="#6e7c86", lw=1.2,
                label="Analytic initial field")
    for a, name, color, marker in zip(maps, names, colors, ("o", "s", "^")):
        values = np.histogram(r, bins=bins, weights=a.ravel())[0][use]/count[use]
        radial.plot(centers, values, label=name, lw=1.8, color=color, marker=marker,
                    markersize=4, markerfacecolor="white", markeredgewidth=1)
    radial.set(xlim=(0., .48), ylim=(-.04, vmax+.035), xlabel="Radius from the inclined axis",
               ylabel="Mean |B| / Bₛ")
    radial.set_yticks([0., .5, 1.])
    radial.grid(axis="y", color=rule)
    radial.set_axisbelow(True)
    radial.legend(loc="upper right", fontsize=9, frameon=True, facecolor="white", framealpha=1.,
                  edgecolor="none", handlelength=2.2)
    radial.tick_params(length=0)
    for side in radial.spines.values():
        side.set_color(rule)
    fig.text(.037, .047, f"Each pixel averages 32 field magnitudes along the axis. "
             f"The dashed circle marks R = 0.3.  Bₛ = 10⁻³.  "
             f"The initial curl retains {100*initial:.2f}% of continuum energy.",
             color=muted, fontsize=9.6)
    fig.savefig(dest, dpi=160, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("states", type=Path)
    parser.add_argument("coupled", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--short", action="store_true")
    args = parser.parse_args()
    plot(*load(args.states, args.coupled, args.short), args.short, args.output)
