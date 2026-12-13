"""Draw the exact periodic polygons recorded by planar-gas. No raster interpolation."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.animation import FFMpegWriter
from matplotlib.collections import PolyCollection
from matplotlib.patches import Rectangle

from frames import L, frames, require

DARK, SKY, PALE, WHITE = "#071421", "#8ce1e3", "#a9c1d0", "#f0f8fb"
BORDER, NEW = "#091426", "#ff52bb"
PALETTE = mpl.colors.LinearSegmentedColormap.from_list(
    "gas", ["#202e50", "#28436d", "#286689", "#1a918b", "#72c9a7", "#ecd88e",
            "#ff9b55", "#ffeeaa"])


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(archive, raw):
    report = json.loads((archive/"report.json").read_bytes())
    rec = report["cases"]["adaptive"]
    if raw:
        require(digest(raw) == rec["run"]["frames"]["packed"], "raw data digest")
        samples = list(frames(raw))
    else:
        path = archive/"adaptive-frames.gz"
        require(digest(path) == rec["samples_sha256"], "sample digest")
        samples = list(frames(path, rec["sample_indices"]))
    for s in samples:
        h = rec["history"][s.epoch]
        s.check(64)
        require(len(s.x) == h["cells"] and abs(h["peak"]/max(s.density)-1) < 1e-12,
                "frame does not match registered reduction")
    return rec, samples


def window(s):
    # Center every close-up on the same physical position, selected at z=0.
    center = np.round(s.centroid[np.argmax(s.density)] * 2) / 2
    return center, 6.


def limits(rec):
    low = min(h["minimum"] for h in rec["history"])
    high = max(h["peak"] for h in rec["history"])
    return mpl.colors.LogNorm(vmin=2**np.floor(np.log2(low)),
                              vmax=2**np.ceil(np.log2(high)))


def setup(ax, center, width, bottom, compact):
    x, y = center
    ax.set_facecolor(DARK)
    ax.set_aspect("equal")
    ax.set_xlim(x-width/2, x+width/2)
    ax.set_ylim(y-width/2, y+width/2)
    ax.set_xticks([x-width/2, x, x+width/2])
    ax.set_yticks([y-width/2, y, y+width/2])
    ax.tick_params(colors=PALE, labelsize=10, labelbottom=bottom, labelleft=not compact,
                   length=0, pad=5)
    for edge in ax.spines.values():
        edge.set_color("#50647a")
        edge.set_linewidth(.5)


def images(s, center, width):
    """Only duplicate actual polygons crossing the viewport's periodic seam."""
    lo, hi = center-width/2, center+width/2
    left = np.minimum.reduceat(s.vertices, s.offset, axis=0)
    right = np.maximum.reduceat(s.vertices, s.offset, axis=0)
    polygons = s.polygons()
    for dx in (-L, 0., L):
        for dy in (-L, 0., L):
            shift = np.array([dx, dy])
            use = ((right+shift >= lo) & (left+shift <= hi)).all(axis=1)
            idx = np.flatnonzero(use)
            if len(idx):
                yield idx, [polygons[i] + shift for i in idx], s.x[idx]+shift


def cells(ax, s, center, width, norm, zoom):
    for idx, polygons, sites in images(s, center, width):
        # Paint values first without antialiased gaps. Cap outline and
        # marker widths at a fraction of each cell's actual size so the
        # dense core remains visible in the whole-box view.
        pitch = 315 * np.sqrt(s.area[idx])/width
        ax.add_collection(PolyCollection(polygons, linewidths=0, edgecolors="none",
            facecolors=PALETTE(norm(s.density[idx])), antialiaseds=False))
        ax.add_collection(PolyCollection(polygons, facecolors="none", edgecolors=BORDER,
            linewidths=np.minimum(.48 if zoom else .18, pitch*.065), antialiaseds=True))
        if zoom:
            new = s.born[idx] > 0
            ax.scatter(*sites[~new].T, s=np.minimum(2.6, (.3*pitch[~new])**2),
                       c=BORDER, lw=0)
            ax.scatter(*sites[new].T, s=np.minimum(10., (.52*pitch[new])**2),
                       c=NEW, edgecolors=BORDER, lw=.32)


def row(fig, y, s, focus, norm, bottom, caption):
    width, height = fig.get_size_inches()
    center, span = focus
    for j in range(3):
        x = .63 + j*4.86
        size = 4.38
        ax = fig.add_axes([x/width, y/height, size/width, size/height])
        zoom = (j == 2)
        origin, side = focus if zoom else (np.array([L/2, L/2]), L)
        setup(ax, origin, side, bottom, j == 1)
        if j == 0:
            ax.scatter(*s.dm[:, :2].T, s=2.9, c=SKY, lw=0)
        else:
            cells(ax, s, origin, side, norm, zoom)
        if j == 1:
            for dx in (-L, 0., L):
                for dy in (-L, 0., L):
                    lower = center-span/2+np.array([dx, dy])
                    if np.all(lower < L) and np.all(lower+span > 0):
                        ax.add_patch(Rectangle(lower, span, span, lw=1.1, ec=WHITE, fc="none"))
        if caption:
            title = ["Dark matter", "Gas density and Voronoi edges",
                     f"Lloyd mesh  /  {span:g} Mpc/h detail"][j]
            ax.set_title(title, fontsize=14, loc="left", pad=12, weight="bold", color=WHITE)


def legend(fig, norm, y):
    fig.text(.042, y, "Gas density / mean", color=WHITE, size=11)
    cax = fig.add_axes([.176, y+.003, .365, .081/fig.get_size_inches()[1]])
    exps = np.arange(np.round(np.log2(norm.vmin)), np.log2(norm.vmax)+1)
    ticks = [2.**e for e in exps if e % 2 == 0]
    cb = fig.colorbar(mpl.cm.ScalarMappable(norm=norm, cmap=PALETTE), cax=cax,
                      orientation="horizontal", ticks=ticks)
    cb.ax.minorticks_off()
    cb.set_ticklabels([f"{t:.3g}×" for t in ticks])
    cb.ax.tick_params(colors=PALE, labelsize=9, length=0, pad=4)
    cb.outline.set_visible(False)
    fig.text(.605, y, "●", color=NEW, size=14)
    fig.text(.622, y, "Added gas sites", color=WHITE, size=11)
    fig.text(.976, y, "Comoving x, y in Mpc/h", color=PALE, size=11, ha="right")


def single(fig, s, focus, norm):
    fig.clear()
    fig.text(.042, .912, "Gas and dark matter in a 50 Mpc/h square", size=22,
             weight="bold", color=WHITE)
    fig.text(.977, .912, f"z = {s.z:.2f}", ha="right", size=20, color=SKY, weight="bold")
    count = len(s.x)
    fig.text(.042, .846, f"{len(s.dm):,} dark-matter particles     /     {count:,} moving gas cells"
             f"     /     {count-len(s.dm):,} insertions     /     Peak gas density   {s.density.max():.1f}× mean",
             color=PALE, size=12)
    row(fig, .83, s, focus, norm, True, True)
    legend(fig, norm, .042)


def history(samples, focus, norm, path):
    fig = plt.figure(figsize=(15.2, 11.6), facecolor=DARK)
    fig.text(.042, .951, "A moving Voronoi mesh follows gas collapse", color=WHITE,
             size=22, weight="bold")
    fig.text(.042, .913, "50 Mpc/h periodic square    /    64² initial cells and 64² dark-matter particles"
             "    /    White box marks the same region at both times", color=PALE, size=12)
    for i, epoch in enumerate((24, 72)):
        s = next(h for h in samples if h.epoch == epoch)
        y = 5.57 if i == 0 else .84
        row(fig, y, s, focus, norm, i == 1, i == 0)
        label = f"z = {s.z:.0f}     /     {len(s.x):,} gas cells"
        fig.text(.011, (y+2.19)/11.6, label, size=12, color=WHITE,
                 ha="center", va="center", rotation=90)
    legend(fig, norm, .023)
    fig.savefig(path, dpi=164)
    plt.close(fig)


def render(archive, out, raw):
    rec, samples = read(archive, raw)
    out.mkdir(exist_ok=True, parents=True)
    focus, norm = window(samples[-1]), limits(rec)
    history(samples, focus, norm, out/"evolution.png")
    fig = plt.figure(figsize=(15.2, 6.9), facecolor=DARK)
    single(fig, samples[-1], focus, norm)
    fig.savefig(out/"gas.png", dpi=180)
    if raw:
        writer = FFMpegWriter(fps=7, codec="libx264", extra_args=[
            "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart"])
        with writer.saving(fig, out/"gas.mp4", dpi=120):
            for s in samples:
                single(fig, s, focus, norm)
                for _ in range(7 if s.epoch == 0 else 13 if s.epoch == 72 else 1):
                    writer.grab_frame()
    plt.close(fig)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--full-stream", type=Path)
    a = p.parse_args()
    render(a.archive, a.out, a.full_stream)
