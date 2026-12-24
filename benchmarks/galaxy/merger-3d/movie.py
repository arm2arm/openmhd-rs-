"""Pictures and a movie of a galaxy run.

usage: movie.py FOLDER HALF_WIDTH_KPC OUT.mp4 [LAST_PICTURE.png]

FOLDER holds snap-*.bin and history.tsv of `examples/galaxy.rs`. Gas and stars are
projected along z (top) and y (bottom). Needs NumPy, Matplotlib and ffmpeg.
"""

import csv
import subprocess
import sys
import tempfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LogNorm

PIXELS, CENTRE = 400, 250.0


def read(path):
    raw = path.read_bytes()
    cells, bodies = np.frombuffer(raw, "<u8", 2)
    time = np.frombuffer(raw, "<f8", 1, 16)[0]
    gas = np.frombuffer(raw, "<f4", cells * 7, 24).reshape(-1, 7).astype(float)
    rest = np.frombuffer(raw, "<f4", bodies * 6, 24 + 28 * cells).reshape(-1, 6).astype(float)
    gas[:, :3] -= CENTRE
    rest[:, :3] -= CENTRE
    return time, gas, rest


def deposit(x, y, mass, size, half):
    """Surface density in solar masses per pc², each mass spread over a Gaussian of its size."""
    edges = np.linspace(-half, half, PIXELS + 1)
    pixel = 2 * half / PIXELS
    image = np.zeros((PIXELS, PIXELS))
    widths = np.clip(size / pixel, 0.7, 40)
    levels = np.round(2 * np.log2(widths)).astype(int)
    frequency = np.fft.fftfreq(PIXELS * 2)
    square = frequency[:, None] ** 2 + np.fft.rfftfreq(PIXELS * 2)[None, :] ** 2
    for level in np.unique(levels):
        pick = levels == level
        part, _, _ = np.histogram2d(y[pick], x[pick], [edges, edges], weights=mass[pick])
        blur = np.exp(-2 * np.pi**2 * 2.0**level * square)
        image += np.fft.irfft2(np.fft.rfft2(part, (PIXELS * 2,) * 2) * blur, (PIXELS * 2,) * 2)[:PIXELS, :PIXELS]
    return np.maximum(image, 0) * 1e10 / (pixel * 1e3) ** 2


def frame(path, half, history, out):
    time, gas, rest = read(path)
    stars = rest[rest[:, 4] > 0]
    young = stars[stars[:, 4] == 3]
    fresh = young[(time - young[:, 5]) < 0.02]
    size = 0.5 * (gas[:, 3] / gas[:, 4]) ** (1 / 3)
    plt.rcParams.update({"font.size": 11, "text.color": "white", "axes.labelcolor": "white",
                         "xtick.color": "white", "ytick.color": "white", "axes.edgecolor": "#777777"})
    figure = plt.figure(figsize=(12, 8), dpi=120, facecolor="black")
    grid = figure.add_gridspec(2, 3, width_ratios=[1, 1, 0.9], wspace=0.05, hspace=0.05,
                               left=0.01, right=0.97, top=0.94, bottom=0.08)
    for row, axis in enumerate((1, 2)):
        for column, (points, width, limits, colours, name) in enumerate((
            (gas, size, (0.1, 300), "inferno", "Gas"),
            (stars, np.full(len(stars), 0.1), (0.3, 3000), "bone", "Stars"),
        )):
            panel = figure.add_subplot(grid[row, column])
            image = deposit(points[:, 0], points[:, axis], points[:, 3], width, half)
            panel.imshow(np.maximum(image, limits[0]), norm=LogNorm(*limits), cmap=colours, origin="lower",
                         extent=[-half, half, -half, half], interpolation="bilinear")
            if column:
                panel.plot(fresh[:, 0], fresh[:, axis], ".", color="#5fb4ff", ms=2, alpha=0.7)
            panel.set(xlim=(-half, half), ylim=(-half, half), xticks=[], yticks=[])
            if row == 0:
                panel.set_title(name if column == 0 else "Stars (blue: younger than 20 million years)", color="white", fontsize=11)
            if column == 0:
                bar = 10 ** np.floor(np.log10(half))
                panel.plot([-0.92 * half, -0.92 * half + bar], [-0.9 * half] * 2, color="white", lw=2)
                panel.text(-0.92 * half + bar / 2, -0.87 * half, f"{bar:g} kpc", ha="center", va="bottom", color="white")
                panel.text(0.95 * half, -0.92 * half, ["from above", "from the side"][row], ha="right", color="white")
    figure.text(0.74, 0.86, f"{time * 1000:.0f} million years", fontsize=18)
    panel = figure.add_subplot(grid[:, 2], facecolor="black")
    panel.set_position([0.74, 0.32, 0.235, 0.42])
    past = [(t, s) for t, s in history if t <= time + 1e-6]
    panel.plot(*zip(*[(1000 * t, s) for t, s in history]), color="#555555", lw=1)
    panel.plot(*zip(*[(1000 * t, s) for t, s in past]), color="#5fb4ff", lw=2)
    panel.set(xlabel="Million years", xlim=(0, 1000 * history[-1][0]), ylim=(0, 1.1 * max(s for _, s in history)))
    panel.set_title("Star formation, solar masses per year", color="white", fontsize=11, loc="left")
    panel.spines[["top", "right"]].set_visible(False)
    figure.savefig(out, facecolor="black")
    plt.close(figure)


def main():
    folder, half, movie = Path(sys.argv[1]), float(sys.argv[2]), sys.argv[3]
    with open(folder / "history.tsv") as file:
        history = [(float(r["gyr"]), float(r["sfr"])) for r in csv.DictReader(file, delimiter="\t")][1:]
    snaps = sorted(folder.glob("snap-*.bin"))
    if len(sys.argv) > 4:
        frame(snaps[-1], half, history, sys.argv[4])
    if movie == "-":
        return
    with tempfile.TemporaryDirectory() as work:
        for index, snap in enumerate(snaps):
            frame(snap, half, history, f"{work}/{index:05d}.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "10", "-i", f"{work}/%05d.png", "-c:v", "libx264",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart", movie], check=True)


if __name__ == "__main__":
    main()
