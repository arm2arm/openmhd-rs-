"""Render the two synchronized histories. Input rows and mesh edges come from Rust."""
import argparse
import lzma
import struct
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

PANEL = 900
WIDTH = 28.0
SIZE = 1920, 1080
FG = "#f3f5fd"
MUTED = "#a9bbd4"
BG = (6, 9, 18)
LEVELS = np.array([0.10, 0.3, 0.8, 1.8, 4, 9, 18, 35, 54])
PALETTE = np.array([BG, (13, 19, 40), (32, 38, 84), (71, 51, 125),
                    (148, 59, 130), (221, 88, 98), (253, 158, 85),
                    (255, 221, 150), (255, 250, 230)])


def history(path):
    with (lzma.open if path.suffix == ".xz" else open)(path, "rb") as f:
        assert f.read(8) == b"DISK0001"
        n, = struct.unpack("<I", f.read(4))
        while record := f.read(8):
            time, = struct.unpack("<d", record)
            data = np.frombuffer(f.read(36*n), "<f4").reshape(n, 9)
            assert np.isfinite(data).all() and (data[:, 4:7] > 0).all()
            m, = struct.unpack("<I", f.read(4))
            edges = np.frombuffer(f.read(16*m), "<f4").reshape(m, 2, 2)
            assert np.isfinite(edges).all()
            yield time, data, edges


def colors(density):
    values = np.log(np.maximum(LEVELS[0], density))
    return np.stack([np.interp(values, np.log(LEVELS), band)
                     for band in PALETTE.T], axis=-1).astype("uint8")


def pixels(pos):
    return PANEL * (0.5 + pos * np.array([1., -1.]) / WIDTH)


def sph_image(a):
    # Deposit each particle bilinearly before convolving with its fixed 2D
    # cubic spline. Padding includes all contributions to the visible field.
    h = 1.5 * 36 / np.sqrt(len(a))
    pad = int(np.ceil(2*h*PANEL/WIDTH)) + 2
    size = PANEL + 2 * pad
    field = np.zeros((size, size))
    xy = pixels(a[:, :2]) + pad - 0.5
    use = ((xy >= 0) & (xy < size-1)).all(axis=1)
    x, y = xy[use].T
    i, j = np.floor([x, y]).astype(int)
    for dx in (0, 1):
        for dy in (0, 1):
            w = (1-abs(x-i-dx))*(1-abs(y-j-dy))
            np.add.at(field, (j+dy, i+dx), a[use, 4]*w/1e6)
    d = np.arange(-pad, pad+1)*WIDTH/PANEL
    q = np.hypot(d[None, :], d[:, None])/h
    kernel = 10/(7*np.pi*h*h)*np.where(
        q < 1, 1-1.5*q*q+0.75*q**3, 0.25*np.maximum(2-q, 0)**3)
    sigma = fftconvolve(field, kernel, mode="same")[pad:-pad, pad:-pad]
    im = Image.fromarray(colors(sigma))
    layer = Image.new("L", (PANEL*3,)*2)
    draw = ImageDraw.Draw(layer)
    for (x, y), density in zip(pixels(a[:, :2])*3, a[:, 5]/1e6):
        opacity = int(150 * np.clip(density/0.75, 0, 1))
        draw.ellipse((x-3.6, y-3.6, x+3.6, y+3.6), fill=opacity)
    im.paste("#fff6e6", (0, 0, PANEL, PANEL), layer.resize(im.size, Image.Resampling.LANCZOS))
    return im


def mesh_image(b, edges):
    # Cell values are constant on the nearest-generator regions. The lines
    # themselves are the solver's exported face segments at this time.
    d = ((np.arange(PANEL)+0.5)/PANEL-0.5)*WIDTH
    xy = np.stack(np.meshgrid(d, -d), axis=-1)
    idx = cKDTree(b[:, :2]).query(xy, workers=4)[1]
    sigma = b[idx, 5]/1e6
    im = Image.fromarray(colors(sigma))
    layer = Image.new("L", (PANEL*3,)*2)
    draw = ImageDraw.Draw(layer)
    for edge in (pixels(edges)*3).reshape(-1, 4):
        draw.line(tuple(edge), fill=205, width=3)
    mask = layer.resize(im.size, Image.Resampling.LANCZOS)
    im.paste("#060816", (0, 0, PANEL, PANEL), mask)
    return im


def font(size, bold=False):
    for name in ("/System/Library/Fonts/Supplemental/Arial" + (" Bold" if bold else "") + ".ttf",
                 "DejaVuSans" + ("-Bold" if bold else "") + ".ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise RuntimeError("Install Arial or DejaVu Sans")


def panel_pair(time, a, b, edges):
    image = Image.new("RGB", SIZE, BG)
    draw = ImageDraw.Draw(image)
    def label(x, y, msg, size, color=FG, bold=False, anchor="lm"):
        draw.text((x, y), msg, font=font(size, bold), anchor=anchor, fill=color)
    for x, name, subtitle, panel in (
        (40, "SPH", f"{len(a):,} gas particles", sph_image(a)),
        (980, "Moving Voronoi", f"{len(b):,} cells  ·  Predictive Lloyd", mesh_image(b, edges)),
    ):
        image.paste(panel, (x, 84))
        label(x+(12 if x == 40 else 145), 49, name, 34, bold=True)
        label(x+(108 if x == 40 else 430), 51, subtitle, 24, MUTED)
        draw.line((x+28, 948, x+28+5*PANEL/WIDTH, 948), fill=FG, width=4)
        label(x+28, 923, "5 kpc", 22)
    draw.line((960, 88, 960, 971), fill="#263045", width=1)
    label(960, 48, f"{time:.1f} Myr", 33, "#ffd899", True, "mm")
    label(52, 1026, "Isolated gas disk", 27, bold=True)
    label(370, 1026, "Gas surface density  (solar masses / pc²)", 23, MUTED)
    values = np.geomspace(0.1, 54, 965)
    image.paste(Image.fromarray(colors(values[None, :])).resize((965, 14)), (885, 1010))
    for tick in (0.1, 0.3, 1, 3, 10, 30, 54):
        xp = 885 + (len(values)-1)*np.log(tick/0.1)/np.log(540)
        label(xp, 1047, f"{tick:g}", 21, MUTED, anchor="mm")
    return image


def paired(a, b):
    for i, (left, right) in enumerate(zip(history(a), history(b), strict=True)):
        t, particles, no_edges = left
        u, cells, edges = right
        assert t == u == i * 1.5 and len(edges) and not len(no_edges)
        assert len(particles) == len(cells)
        if i == 0:
            np.testing.assert_array_equal(particles[:, :5], cells[:, :5])
        yield t, particles, cells, edges


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sph", type=Path)
    parser.add_argument("lloyd", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--movie", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    if args.movie:
        pipe = subprocess.Popen([
            "ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-video_size", "1920x1080", "-r", "12", "-i", "-", "-an", "-c:v", "libx264",
            "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            str(args.output/"isolated-disk.mp4")], stdin=subprocess.PIPE)
    for i, frame in enumerate(paired(args.sph, args.lloyd)):
        if not args.movie and i not in (0, 1, 48, 96):
            continue
        image = panel_pair(*frame)
        if i in (0, 1, 48, 96):
            image.save(args.output/f"disk-{i:03d}.png")
        if args.movie:
            pipe.stdin.write(image.tobytes())
        if i % 12 == 0:
            print(i, frame[0], flush=True)
    if args.movie:
        pipe.stdin.close()
        assert pipe.wait() == 0 and i == 96


if __name__ == "__main__":
    main()
