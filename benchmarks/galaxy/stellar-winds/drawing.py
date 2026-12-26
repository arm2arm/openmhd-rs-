"""Shared display primitives for images and movie frames."""
from functools import lru_cache
from pathlib import Path

import matplotlib
import numpy as np
from PIL import ImageFont
from scipy.ndimage import gaussian_filter

INK, SOFT, DIM = "#f4f7fc", "#c5d3e2", "#91a8bf"
GOLD, OUT, IN = "#ffda79", "#ff7352", "#55d9f3"
NIGHT, CUT, GRID = "#08111e", "#101f32", "#263d53"
FONTS = Path(matplotlib.get_data_path()) / "fonts" / "ttf"


@lru_cache(None)
def font(size, bold=False):
    return ImageFont.truetype(str(FONTS / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")), size)


def label(draw, point, text, size, colour=INK, bold=False, anchor="lt", shadow=False):
    draw.text(point, text, font=font(size, bold), fill=colour, anchor=anchor,
              stroke_width=2 if shadow else 0, stroke_fill=NIGHT)


def deposit(x, y, weight, width, height, scale, sigma):
    """Project a sum onto square pixels and blur by sigma kpc for display."""
    ix = np.floor(width/2 + x*scale).astype(int)
    iy = np.floor(height/2 - y*scale).astype(int)
    ok = (ix >= 0) & (ix < width) & (iy >= 0) & (iy < height)
    flat = np.bincount((iy * width + ix)[ok], weight[ok], minlength=width*height)
    a = flat.reshape(height, width).astype(np.float32)
    return gaussian_filter(a, scale*sigma, mode="constant") * scale**2


def ruler(draw, x, y, length, text):
    draw.line((x, y, x+length, y), fill=INK, width=3)
    for t in (x, x + length):
        draw.line((t, y-5, t, y+5), fill=INK, width=2)
    label(draw, (x + length/2, y-10), text, 17, INK, anchor="mb", shadow=True)
