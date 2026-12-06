"""Render the verified C1 dark-matter density projections as a movie."""

import argparse
import csv
import math
from pathlib import Path
import shutil
import subprocess

import matplotlib
matplotlib.use("Agg")
from matplotlib import colors, pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np

from run_adaptive_interval import pin, read, require, save


BACKGROUND = "#0b111c"
INK = "#f3eee9"
MUTED = "#a9b5c6"
ACCENT = "#fbd289"
NORM = colors.LogNorm(0.35, 18)
PALETTE = "magma"
SMOOTHING_PIXELS = 3.2


def periodic_gaussian(density, sigma):
    dimension = density.shape[0]
    wave = 2 * math.pi * np.fft.fftfreq(dimension)
    window = np.exp(-0.5 * (sigma * wave) ** 2)
    return np.fft.ifft2(np.fft.fft2(density) * window[:, None] * window[None, :]).real


def load_frames(root):
    plan = read(root / "plan.json")
    result = read(root / "result.json")
    metadata = result["snapshots"]
    epochs = plan["evolution"]["scale_factors"]
    side = plan["projection"]["grid"]
    require(len(metadata) == len(epochs) == 16 and epochs[-1] == 1
            and result["plan"] == pin(root / "plan.json")
            and result["binary"] == plan["evolution"]["binary"], "verified simulation result")
    images = []
    for index, (record, scale) in enumerate(zip(metadata, epochs)):
        base = root / "snapshots" / f"{index:02}"
        path = base / "density.npy"
        require(read(base / "receipt.json") == record and pin(path) == record["projection"]
                and record["index"] == index and record["a"] == scale and record["z"] == 1.0 / scale - 1.0
                and record["count"] == plan["initial"]["particles"], "one verified projection per exact epoch")
        density = np.load(path, allow_pickle=False)
        require(density.shape == (side, side) and np.isfinite(density).all() and (density >= 0).all()
                and math.isclose(density.mean(), 1, abs_tol=2e-14), "normalized projected density")
        images.append(periodic_gaussian(density, SMOOTHING_PIXELS))
    require(metadata[0]["steps"] == 0 and metadata[-1]["steps"] == result["total_steps"]
            and all(b["steps"] > a["steps"] for a, b in zip(metadata, metadata[1:])),
            "increasing completed evolution clock")
    return plan, metadata, images


def aperture(final, length):
    # Keep one physical aperture throughout the movie. Center it on a dense
    # region selected in the last frame and leave it inside the periodic box.
    n = final.shape[0]
    half = round(n * 7 / length)
    broad = periodic_gaussian(final, n * 2 / length)
    section = broad[half:n-half, half:n-half]
    row, col = map(int, np.unravel_index(section.argmax(), section.shape))
    return col, col + 2 * half, row, row + 2 * half


def garnish(axes, extent, bar):
    x0, x1, y0, y1 = extent
    left = x0 + 0.051 * (x1 - x0)
    row = y0 + 0.060 * (y1 - y0)
    axes.plot((left, left + bar), (row, row), color=INK, linewidth=1.6)
    axes.text(left, row + 0.022 * (y1 - y0), rf"{bar:g} $h^{{-1}}$ Mpc",
              fontsize=11, color=INK, va="bottom")
    axes.set_xticks([])
    axes.set_yticks([])
    for spine in axes.spines.values():
        spine.set_edgecolor("#344158")
        spine.set_linewidth(0.8)


def render_frame(path, box, zoom, density, epoch, count):
    n = density.shape[0]
    i0, i1, j0, j1 = zoom
    scale = box / n
    region = (i0 * scale, i1 * scale, j0 * scale, j1 * scale)
    fig = plt.figure(figsize=(16, 9), facecolor=BACKGROUND)
    try:
        fig.text(0.055, 0.945, "Growth of the cosmic web", color=INK, fontsize=32, weight="bold", va="center")
        fig.text(0.947, 0.945, "OPENMHD-RS", color=ACCENT, fontsize=13, weight="bold", ha="right", va="center")
        full = fig.add_axes((0.055, 0.113, 0.447, 0.781))
        large = full.imshow(density, origin="lower", extent=(0, box, 0, box), cmap=PALETTE,
                            norm=NORM, interpolation="bilinear")
        full.add_patch(Rectangle((region[0], region[2]), region[1] - region[0], region[3] - region[2],
                                 edgecolor=ACCENT, fill=False, linewidth=1.4, linestyle=(0, (4, 3))))
        garnish(full, (0, box, 0, box), 10)

        x = 0.554
        fig.text(x, 0.858, f"z = {epoch['z']:.2f}", color=INK, fontsize=44, weight="bold", va="top")
        fig.text(x, 0.752, f"Scale factor  {epoch['a']:.4f}", color=MUTED, fontsize=17, va="top")
        fig.text(x, 0.684, "Fixed zoom into the same comoving region", color=ACCENT, fontsize=13, va="top")
        detail = fig.add_axes((x, 0.147, 0.283, 0.501), anchor="W")
        detail.imshow(density[j0:j1, i0:i1], origin="lower", extent=region, cmap=PALETTE,
                      norm=NORM, interpolation="bilinear")
        garnish(detail, region, 3)

        color_axis = fig.add_axes((0.867, 0.194, 0.011, 0.396))
        legend = fig.colorbar(large, cax=color_axis, ticks=[0.35, 1, 3, 10, 18])
        legend.ax.set_yticklabels(["0.35", "1", "3", "10", "18"])
        legend.ax.tick_params(colors=MUTED, labelsize=10, length=3)
        legend.outline.set_edgecolor("#344158")
        fig.text(0.859, 0.622, r"$\Sigma / \overline{\Sigma}$", color=INK, fontsize=13, va="center")

        timeline = fig.add_axes((x, 0.075, 0.359, 0.048))
        timeline.set(xlim=(-0.4, count - 0.6), ylim=(-0.5, 0.6))
        timeline.axis("off")
        timeline.plot([0, count - 1], [0, 0], color="#344158", lw=1.2)
        timeline.scatter(range(count), [0] * count, s=12, color=MUTED)
        timeline.scatter(epoch["index"], 0, color=ACCENT, s=66, zorder=3)
        fig.text(x, 0.058, "z = 63", color=MUTED, fontsize=11)
        fig.text(0.915, 0.058, "z = 0", color=MUTED, fontsize=11, ha="right")
        fig.text(0.055, 0.065, r"$128^3$ dark-matter particles  ·  50 $h^{-1}$ Mpc periodic box",
                 color=MUTED, fontsize=13)
        fig.text(0.055, 0.035, "Mass projected through the full box  ·  logarithmic output spacing",
                 color=MUTED, fontsize=11)
        fig.savefig(path, dpi=120, facecolor=BACKGROUND)
    finally:
        plt.close(fig)


def render(root, output):
    plan, epochs, frames = load_frames(root)
    box = plan["initial"]["box_length"]
    zoom = aperture(frames[-1], box)
    output.mkdir()
    for epoch, frame in zip(epochs, frames):
        render_frame(output / f"frame-{epoch['index']:02}.png", box, zoom, frame, epoch, len(frames))
    poster = output / "cosmic-web-z0.png"
    movie = output / "cosmic-web-128.mp4"
    shutil.copyfile(output / "frame-15.png", poster)
    command = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-framerate", "5/4",
               "-i", str(output / "frame-%02d.png"), "-vf", "fps=30,tpad=stop_mode=clone:stop_duration=2",
               "-c:v", "libx264", "-threads", "4", "-pix_fmt", "yuv420p", "-preset", "medium", "-crf", "19",
               "-movflags", "+faststart", str(movie)]
    subprocess.run(command, check=True)
    with (output / "snapshots.csv").open("x", newline="") as stream:
        fields = ["index", "a", "z", "steps", "count", "total_mass", "bytes", "sha256"]
        rows = csv.DictWriter(stream, fieldnames=fields)
        rows.writeheader()
        for epoch in epochs:
            rows.writerow({key: (epoch[key] if key in epoch else epoch["raw"][key]) for key in fields})
    save(output / "media.json", dict(source=pin(root / "result.json"), renderer=pin(Path(__file__)),
                                     poster=pin(poster), movie=pin(movie), command=command,
                                     frames=[pin(output / f"frame-{i:02}.png") for i in range(len(epochs))],
                                     smoothing_pixels=SMOOTHING_PIXELS, aperture_pixels=zoom))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("acquired", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    render(arguments.acquired, arguments.output)
