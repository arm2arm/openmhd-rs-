#!/usr/bin/env python3
"""Measure a few features in the owner's referenced PDF. No figure pixels are saved."""
import hashlib
from pathlib import Path
import sys
import numpy as np
import pymupdf
from scipy.ndimage import maximum_filter
from scipy.signal import fftconvolve
from scipy.spatial import cKDTree

PDF_SHA = "cc02d4c5dbb048726fbb7fb26fb4dcffa0288015b9cb4107082a9ee69a20ac13"
COLOURS = [(255, 127, 14), (44, 160, 44), (214, 39, 40), (148, 103, 189), (140, 86, 75)]


def raster(doc, ref):
    img = pymupdf.Pixmap(doc, ref)
    return np.frombuffer(img.samples, np.uint8).reshape(img.height, img.width, 3)


def half_height(image, colour):
    # The numerical solution uses open circles. Ignore crosses and the legend.
    # Calibrated against the panel ticks at 0.01 and 10, and density 1 and 0.
    x0, y0 = 1030, 715
    mask = np.all(image[y0:1220, x0:1850] == colour, axis=-1)
    y, x = np.mgrid[-16:17, -16:17]
    ring = (np.abs(np.hypot(y, x)-12.3) <= 1.65).astype(float)
    score = fftconvolve(mask.astype(float), ring/ring.sum(), mode="same")
    j, i = np.nonzero((maximum_filter(score, 19) == score) & (score > .75))
    if len(i) < 3:
        return None
    r = (1877. - y0 - j) / 1820.
    if min(r) > .5 or max(r) < .5:
        return None
    log_x = -2 + (x0 + i - 251.) * 3 / 2093.
    return 10**np.polyval(np.polyfit(r - .5, log_x, 2), 0)


def extract(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("the coordinates require the registered preprint")
    doc = pymupdf.open(path)
    # Pixel locations of the -8 and -3 labels on the horizontal colour bar.
    bar = raster(doc, 620)[75, 35:1887]
    colour, inverse = np.unique(bar, axis=0, return_inverse=True)
    pixels = np.arange(35, 1887)
    values = np.array([np.median(pixels[inverse == j]) for j in range(len(colour))])
    values = -8 + (values - 287)*5/(1890-287)
    palette = cKDTree(colour)
    for row, xi in enumerate((1, 10, 100)):
        left, right = raster(doc, 613+2*row), raster(doc, 614+2*row)
        for k, colour in enumerate(COLOURS):
            h = half_height(left, colour)
            if h is not None:
                print(f"HEIGHT {xi} {k} {h:.4g}")
        # Sample only 25 separated positions per panel. Reject contours, labels
        # and saturation at either end of the bar. Coordinates are map indices.
        for i in range(10, 100, 20):
            for j in range(10, 100, 20):
                px = round(313 + 1860*i/100)
                py = round(1901 - 1848*j/100)
                patch = right[py-4:py+5, px-4:px+5].reshape(-1, 3)
                dist, which = palette.query(patch)
                valid = values[which[dist < 4]]
                if len(valid) < 42:
                    continue
                value = np.median(valid)
                if -8.73 < value < -3.04:
                    print(f"COLOUR {xi} {i} {j} {value:.3f}")


if __name__ == "__main__":
    extract(Path(sys.argv[1]))
