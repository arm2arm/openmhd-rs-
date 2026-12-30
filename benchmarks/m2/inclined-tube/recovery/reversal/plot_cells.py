"""Show the accepted change in absolute axial field in projected tube coordinates."""
import argparse
from hashlib import sha256
import json
import lzma
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import SymLogNorm
import numpy as np

HERE = Path(__file__).resolve().parent
INK, TEXT = "#112f45", "#495e6d"


def changes(grid, archive):
    n = grid["n"]
    payload = archive.read_bytes()
    if sha256(payload).hexdigest() != grid["frames_xz"]:
        raise ValueError(f"unmatched frames for N={n}")
    blob = lzma.decompress(payload)
    begin = len(f"PAIRED_TUBE_1 {n}\n")
    stride = 8+2*n**3*208

    def axial(i):
        start = begin+stride*(1+(i-10)*(n//16))
        row = memoryview(blob)[start:start+stride]
        cells = np.frombuffer(row[8:], dtype="<f8").reshape(-1, 26)
        b = cells[:, [10, 20]]
        return np.abs(2*cells[:, [12, 22]]-b)/np.sqrt(5*grid["initial_b2"])

    delta = (axial(12)-axial(11))*1e6
    # (2x + z)N = 2i + k + 1.5 for cell (i,j,k). Each bin contains
    # N samples along the tube. Keep the same owners at both ends.
    k, j, i = np.indices((2*n, n, n))
    index = (j*2*n+(2*i+k+1) % (2*n)).ravel()
    dx, dy = 1/(n*np.sqrt(5)), 1/n
    t = 11/1024
    x = ((np.arange(2*n)+.5-4*n*t+n) % (2*n)-n)*dx
    y = ((np.arange(n)+.5-n*t+.5*n) % n-.5*n)*dy
    extent = (x.min()-dx/2, x.max()+dx/2, y.min()-dy/2, y.max()+dy/2)
    maps = []
    for field in delta.T:
        data = np.bincount(index, weights=field).reshape(n, 2*n)/n
        maps.append(data[np.argsort(y)][:, np.argsort(x)])
    return maps, extent


def plot(report, files, output):
    data = [changes(grid, archive) for grid, archive in zip(report["grids"], files)]
    vmax = 10*np.ceil(max(np.max(np.abs(pair)) for pair, _ in data)/10)
    norm = SymLogNorm(linthresh=vmax/100, vmin=-vmax, vmax=vmax, base=10)
    plt.rcParams.update({"text.color": INK, "axes.labelcolor": TEXT, "xtick.color": TEXT,
                         "ytick.color": TEXT, "font.size": 10, "axes.titlecolor": INK})
    fig, panels = plt.subplots(2, 2, figsize=(9.4, 9.0))
    fig.subplots_adjust(left=.1, right=.806, bottom=.125, top=.827, wspace=.105, hspace=.16)
    fig.text(.055, .947, "Where the absolute axial field changes", weight="bold", fontsize=17)
    fig.text(.055, .90, "Accepted changes from 11/1024 to 12/1024, averaged along the tube axis.",
             fontsize=10.6, color=TEXT)
    for col, (maps, extent) in enumerate(data):
        for row, name in enumerate(("Drift", "Local")):
            ax = panels[row, col]
            image = ax.imshow(maps[row], origin="lower", extent=extent, interpolation="none",
                              norm=norm, cmap="RdBu_r")
            for r in (1/16, .3-1/16, .3+1/16):
                ax.add_patch(plt.Circle((0, 0), r, fill=False, lw=.87, ls="--", color=INK))
            ax.set_title(f"{name}   ·   N = {16*(col+1)}", weight="bold", fontsize=11, pad=6)
            ax.set_xticks([-.4, -.2, 0, .2, .4])
            ax.set_yticks([-.4, -.2, 0, .2, .4])
            ax.tick_params(length=2, labelsize=8, labelleft=col == 0, labelbottom=row == 1)
            if row:
                ax.set_xlabel("x′")
            if col == 0:
                ax.set_ylabel("y′")
            for spine in ax.spines.values():
                spine.set_color("#b5c5ce")
    legend = fig.add_axes((.842, .24, .023, .485))
    ticks = vmax*np.array([-1, -.1, -.01, 0, .01, .1, 1])
    c = fig.colorbar(image, cax=legend, ticks=ticks)
    c.ax.set_yticklabels([f"{t:g}" for t in ticks])
    c.ax.tick_params(labelsize=8, length=3)
    c.outline.set_visible(False)
    c.ax.set_title("Δ axial ratio\n× 10⁶", fontsize=9.6, pad=10)
    fig.text(.055, .045, "Dashed circles mark the radial bins at the start of the interval. The colour scale is linear near zero and logarithmic beyond.",
             fontsize=9, color=TEXT)
    fig.savefig(output, dpi=154, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("coarse", type=Path)
    cli.add_argument("fine", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    plot(json.loads((HERE / "report.json").read_bytes()), (args.coarse, args.fine), args.output)
