"""Publish measured planar epochs. No particle interpolation or density smoothing."""
import argparse
import hashlib
import json
from pathlib import Path

import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
import numpy as np

from density import deposit
from run_case import L

BG, FIELD, TEXT, QUIET, POINT = "#091321", "#050b14", "#f0f6fc", "#a9bed1", "#76ede3"
INK, SUB, TEAL, GRID = "#112D43", "#496075", "#007E8D", "#DAE3E9"
COLOR = mpl.colors.LinearSegmentedColormap.from_list(
    "columns", [FIELD, "#12203f", "#1a4165", "#166074", "#178287",
                "#68c5a5", "#e7e3a8", "#ffae58", "#fff5db"])


def load(archive):
    report = json.loads((archive / "report.json").read_bytes())
    samples = archive / "samples.npz"
    if hashlib.sha256(samples.read_bytes()).hexdigest() != report["samples_sha256"]:
        raise ValueError("unrecognized planar data")
    with np.load(samples, allow_pickle=False) as data:
        s = dict(data)
    density = np.stack([deposit(p) for p in s["xy"]])
    if not len(report["fine"]) == len(s["a"]) == len(density) == 73:
        raise ValueError("unexpected epoch count")
    for h, epoch, grid in zip(report["fine"], s["a"], density):
        if h["a"] != epoch or not np.isclose(h["peak"], grid.max(), atol=1e-12, rtol=0):
            raise ValueError("density differs from receipt")
    if not np.allclose(density[-1], s["fine_end"], rtol=0, atol=1e-12):
        raise ValueError("unexpected endpoint")
    return report, s, density


def scale(density):
    maximum = max(8, 2 ** int(np.ceil(np.log2(density.max()))))
    return mpl.colors.FuncNorm((lambda r: np.log1p(5*r), lambda t: np.expm1(t)/5),
                               vmin=0.0, vmax=maximum)


def axes(fig, left, bottom, size, first, lower):
    width, height = fig.get_size_inches()
    ax = fig.add_axes([left/width, bottom/height, size/width, size/height], facecolor=FIELD)
    ax.set_aspect("equal")
    ax.set(xlim=(0, L), ylim=(0, L), xticks=[0, 25, 50], yticks=[0, 25, 50])
    ax.tick_params(length=0, pad=5, labelsize=10, colors=QUIET, labelleft=first, labelbottom=lower)
    for edge in ax.spines.values():
        edge.set_color("#314559")
        edge.set_linewidth(.6)
    return ax


def particles(ax, xy):
    return ax.scatter(*xy.reshape(-1, 2).T, s=1.6, color=POINT, alpha=.92,
                      linewidths=0, edgecolors="none")


def nodes(rho):
    # CIC samples live on mesh nodes. Each periodic edge therefore shows
    # a half pixel from node zero, with the other half on the opposite edge.
    return np.pad(rho, ((0, 1), (0, 1)), mode="wrap")


def field(ax, rho, norm):
    h = L / 128
    return ax.imshow(nodes(rho), origin="lower", interpolation="nearest",
                     extent=(-h, L+h, -h, L+h), cmap=COLOR, norm=norm)


def bar(fig, image, x, y, w):
    cax = fig.add_axes([x, y, w, .014])
    ticks = [0, .25, 1, 4, 16, 64, 256, 1024]
    ticks = [k for k in ticks if k <= image.norm.vmax]
    if image.norm.vmax >= 2*ticks[-1]:
        ticks.append(image.norm.vmax)
    cb = fig.colorbar(image, cax=cax, orientation="horizontal", ticks=ticks)
    cb.set_ticklabels([f"{k:g}×" for k in ticks])
    cb.ax.tick_params(length=0, colors=QUIET, labelsize=10, pad=5)
    cb.outline.set_visible(False)


def sequence(report, data, density, path):
    norm = scale(density)
    fig = plt.figure(figsize=(14.6, 9.2), facecolor=BG)
    fig.text(.05, .94, "Gravitational collapse in a 50 Mpc/h square", size=22,
             color=TEXT, weight="bold")
    fig.text(.05, .898, "64² collisionless particles   /   64² periodic force mesh   /   "
             "Comoving x and y in Mpc/h   /   Same density scale throughout", color=QUIET, size=12)
    for j, k in enumerate([0, 24, 40, 72]):
        x = .76 + j*3.48
        y = report["fine"][k]
        fig.text(x/14.6, .84, f"z = {y['z']:.0f}", color=TEXT, weight="bold", size=14)
        fig.text((x+3.16)/14.6, .84, f"peak  {y['peak']:.2f}×", ha="right", color=QUIET, size=11)
        top = axes(fig, x, 4.38, 3.16, j == 0, False)
        bottom = axes(fig, x, .99, 3.16, j == 0, True)
        particles(top, data["xy"][k])
        img = field(bottom, density[k], norm)
    fig.text(.013, .647, "Particles", rotation=90, color=TEXT, ha="center", va="center", size=12)
    fig.text(.013, .28, "Density", rotation=90, color=TEXT, ha="center", va="center", size=12)
    fig.text(.052, .029, "Density / box mean", color=TEXT, size=11)
    bar(fig, img, .212, .041, .355)
    fig.text(.984, .029, "OpenMHD-RS   /   REANA   /   " + report["build"]["source"][:10],
             color=QUIET, ha="right", size=10)
    fig.savefig(path, dpi=155)
    plt.close(fig)


def movie(report, data, density, path):
    fig = plt.figure(figsize=(12.8, 7.2), facecolor=BG, dpi=120)
    fig.text(.05, .927, "Gravitational collapse in a 50 Mpc/h square",
             size=20, color=TEXT, weight="bold")
    time = fig.text(.948, .927, "", size=17, color=POINT, ha="right", weight="bold")
    fig.text(.05, .869, "64² collisionless particles", color=QUIET, size=12)
    fig.text(.537, .869, "Density on the 64² gravitational mesh", color=QUIET, size=12)
    left = axes(fig, .65, .81, 5.32, True, True)
    right = axes(fig, 6.87, .81, 5.32, True, True)
    pts = particles(left, data["xy"][0])
    pts.set_sizes([3.8])
    img = field(right, density[0], scale(density))
    metric = fig.text(.05, .035, "", size=11, color=TEXT)
    fig.text(.537, .035, "Relative to mean", color=TEXT, size=10)
    bar(fig, img, .68, .055, .271)
    writer = FFMpegWriter(fps=8, codec="libx264", extra_args=[
        "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart"])
    with writer.saving(fig, path, dpi=120):
        for i, t in enumerate(report["fine"]):
            time.set_text(f"z = {t['z']:.2f}     a = {t['a']:.3f}")
            pts.set_offsets(data["xy"][i].reshape(-1, 2))
            img.set_data(nodes(density[i]))
            metric.set_text(f"Comoving Mpc/h     /     Peak density  {t['peak']:.2f}× mean")
            for _ in range(8 if i == 0 else 15 if i == len(density)-1 else 1):
                writer.grab_frame()
    plt.close(fig)


def sensitivity(report, data, path):
    fig = plt.figure(figsize=(13, 5.85), facecolor="white")
    fig.text(.05, .914, "Which structures survive a resolution change?", size=19, weight="bold", color=INK)
    fig.text(.05, .845, "Same input waves and phases at z = 0. Both runs measured on the same 64² grid.",
             color=SUB, size=12)
    norm = scale(np.stack((data["fine_end"], data["spatial_end"])))
    for j, name in enumerate(("fine", "spatial")):
        ax = axes(fig, .65 + j*4.05, 1.0, 3.63, not j, True)
        img = field(ax, data[name + "_end"], norm)
        ax.tick_params(colors=SUB)
        ax.set_title(("64² particles and mesh", "128² particles and mesh")[j],
                     loc="left", size=12, color=INK, pad=9, weight="bold")
    ax = fig.add_axes([.716, .172, .255, .616])
    ax.set_title("Growing-wave control", loc="left", color=INK, size=12, pad=9, weight="bold")
    ax.plot(data["a"], data["predicted"]*100, lw=2, color=INK, label="Linear theory")
    ix = list(range(0, 73, 4))
    ax.plot(data["a"][ix], data["measured"].real[ix]*100, "o", ms=5, mfc="white",
            mew=1.5, mec=TEAL, label="64² solver")
    ax.set(ylim=(0, 1.06), xlim=(0, 1.02), xlabel="Scale factor a", ylabel="Wave amplitude (%)")
    ax.grid(axis="y", color=GRID)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(length=0, pad=5)
    ax.legend(loc="upper left", frameon=False, handlelength=1.6)
    relative = report["comparisons"]["fine_spatial"]["relative_l2"]*100
    fig.text(.05, .044, f"Density modes 1–8 differ by {relative:.1f}% in relative L2.   "
             "Both maps span 50 comoving Mpc/h per side.", color=SUB, size=11)
    fig.savefig(path, dpi=145)
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--movie", action="store_true")
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    metadata, samples, rho = load(args.archive)
    sequence(metadata, samples, rho, args.destination/"collapse.png")
    sensitivity(metadata, samples, args.destination/"resolution.png")
    if args.movie:
        movie(metadata, samples, rho, args.destination/"collapse.mp4")
