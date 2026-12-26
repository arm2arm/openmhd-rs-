#!/usr/bin/env python3
"""Intrinsic broad-band stellar maps of the isolated disc. No dust or gas emission."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

from light import BANDS, Disc, model
from measure import CASES, picture
from drawing import deposit, label, ruler, NIGHT, INK, SOFT


def project(x, flux, width, height, size, axis, adaptive=True):
    """Gaussian deposition, flux per square kpc at common pixel scale in all bands."""
    scale = width/size
    if adaptive:
        separation = cKDTree(x[:, [0, axis]]).query(x[:, [0, axis]], k=[9])[0][:, 0]
        widths = np.array([.032, .05, .08, .125, .20])
        assignment = np.searchsorted(np.sqrt(widths[1:]*widths[:-1]), .52*separation)
    else:
        widths = [.095]
        assignment = np.zeros(len(x), dtype=int)
    raw = np.zeros((height, width, 3), dtype=np.float32)
    for i, sigma in enumerate(widths):
        ok = assignment == i
        for c in range(3):
            raw[:, :, c] += deposit(x[ok, 0], x[ok, axis], flux[ok, c], width, height, scale, sigma)
    return raw


def display(raw):
    """Fixed colour gains and one intensity stretch preserve pixel flux ratios."""
    rgb = raw * np.array([1., 1.20, 1.85], np.float32)
    peak = rgb.max(axis=2)
    intensity = np.arcsinh(peak/1.6e-8) / np.arcsinh(7.e-6/1.6e-8)
    rgb *= (np.minimum(1, intensity) / np.maximum(peak, 1.e-30))[..., None]
    return Image.fromarray(np.uint8(np.clip(rgb*255, 0, 255)))


def final(root, dest, case, light):
    folder = root / case
    disc = Disc(folder / "restart.bin", light)
    time, _, star = picture(folder / "frame-0100.bin")
    x, flux = disc.at(time, star, bulge=True)
    total = flux.sum(axis=0)
    print(case, len(x), "stellar particles; Z", disc.z.min(), disc.z.max(),
          "total Lnu", total, "AB colours U-B, B-V", -2.5*np.log10(total[2:0:-1]/total[1::-1]))
    for axis, name, size, width, height in ((1, "face", 30, 2400, 2400), (2, "edge", 30, 2400, 800)):
        raw = project(x, flux, width, height, size, axis)
        if not (np.all(raw >= 0) and np.isfinite(raw).all()):
            raise ValueError(f"{case}: invalid image")
        prefix = dest/f"{case}-{name}"
        np.savez_compressed(prefix.with_suffix(".npz"), lnu_per_kpc2=raw, bands=BANDS,
                            kpc_per_pixel=size/width, time_gyr=time)
        display(raw).save(prefix.with_suffix(".png"))


def plate(dest, *, dust=False):
    out = Image.new("RGB", (2400, 1862), NIGHT)
    draw = ImageDraw.Draw(out)
    title = "A barred spiral seen through dust" if dust else "Starlight in a barred spiral"
    label(draw, (46, 37), title, 55, INK, True)
    label(draw, (2354, 43), "500 Myr", 46, INK, True, "rt")
    label(draw, (47, 120), "HST / WFC3 UVIS2     •     Mock stellar light     •     Same colours and exposure in both runs", 29, SOFT)
    for i, case in enumerate(("kinetic", "thermal")):
        x = 46 + i*1166
        label(draw, (x, 194), ("With stellar winds", "Thermal feedback only")[i], 31, INK, True)
        face = Image.open(dest/f"{case}-face.png").resize((1142, 1142), Image.Resampling.LANCZOS)
        out.paste(face, (x, 247))
        ruler(draw, x+24, 1360, round(1142*5/30), "5 kpc")
        edge = Image.open(dest/f"{case}-edge.png").resize((1142, 381), Image.Resampling.LANCZOS)
        out.paste(edge, (x, 1400))
        ruler(draw, x+24, 1750, round(1142/6), "5 kpc")
    for x, name, colour in ((50, "R   F555W  ·  V", "#ff947a"), (480, "G   F438W  ·  B", "#74e5b3"),
                            (914, "B   F336W  ·  U", "#83bfff")):
        label(draw, (x, 1806), name, 25, colour, True)
    note = "Milky Way dust model" if dust else "No dust attenuation"
    label(draw, (2354, 1806), "Face-on and edge-on    /    " + note, 25, SOFT, anchor="rt")
    return out


if __name__ == "__main__":
    root, data, dest = map(Path, sys.argv[1:])
    dest.mkdir(parents=True, exist_ok=True)
    light = model(data)
    for case in CASES:
        final(root, dest, case, light)
    plate(dest).save(dest/"stars.png")
