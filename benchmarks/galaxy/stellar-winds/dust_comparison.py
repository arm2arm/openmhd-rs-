#!/usr/bin/env python3
"""Compare matched bands. Compute the removed fraction before display gains."""
import json
from pathlib import Path
import sys

import matplotlib as mpl
import numpy as np
from PIL import Image, ImageDraw

from drawing import label, ruler, NIGHT, INK, SOFT

PALETTE = mpl.colormaps["magma"]
ROWS = ("Intrinsic starlight", "Starlight through dust", "V-band light removed")


def removed(original, dest, name):
    with np.load(original / (name+".npz")) as a, np.load(dest / (name+".npz")) as b:
        np.testing.assert_array_equal(a["bands"], b["bands"])
        if a["bands"][0] != "f555w":
            raise ValueError("expected F555W first")
        original_v, attenuated_v = a["lnu_per_kpc2"][:, :, 0], b["lnu_per_kpc2"][:, :, 0]
    lost = np.zeros_like(original_v)
    np.divide(original_v-attenuated_v, original_v, out=lost, where=original_v >= 1.6e-9)
    if not ((lost >= 0) & (lost <= 1)).all():
        raise ValueError("invalid flux ratio")
    return Image.fromarray(PALETTE(lost, bytes=True)[:, :, :3])


def compare(original, dest):
    stats = json.loads((dest/"dust.json").read_text())["cases"]
    out = Image.new("RGB", (2400, 1590), NIGHT)
    draw = ImageDraw.Draw(out)
    label(draw, (46, 37), "How much starlight does the disc hide?", 53, INK, True)
    label(draw, (2354, 45), "500 Myr", 40, INK, True, "rt")
    label(draw, (47, 119), "Edge-on    /    30 kpc across    /    HST WFC3 UVIS2    /    F555W, F438W and F336W in red, green and blue", 29, SOFT)
    for i, case in enumerate(("kinetic", "thermal")):
        x = 46 + i*1166
        label(draw, (x, 193), ("With stellar winds", "Thermal feedback only")[i], 33, INK, True)
        for view in ("face", "edge"):
            removed(original, dest, f"{case}-{view}").save(dest/f"loss-{case}-{view}.png")
        images = (original/f"{case}-edge.png", dest/f"{case}-edge.png", dest/f"loss-{case}-edge.png")
        for j, p in enumerate(images):
            y = 247 + j*398
            with Image.open(p) as image:
                out.paste(image.resize((1142, 381), Image.Resampling.LANCZOS), (x, y))
            label(draw, (x+24, y+20), ROWS[j], 26, SOFT, True, shadow=True)
            if j == 0:
                ruler(draw, x+24, y+345, round(1142/6), "5 kpc")
            if j == 2:
                fraction = 1-stats[case]["views"]["edge"]["transmitted"][0]
                label(draw, (x+1116, y+20), f"{fraction:.1%} integrated", 26, INK, True, "rt", True)
    label(draw, (46, 1491), "Fraction of V light removed", 28, INK, True)
    x, y, w = 555, 1480, 1770
    ramp = PALETTE(np.linspace(0, 1, w), bytes=True)[None, :, :3]
    out.paste(Image.fromarray(ramp).resize((w, 28)), (x, y))
    for f in (0, .25, .5, .75, 1.):
        label(draw, (x+round(f*w), y+43), f"{f:.0%}", 24, SOFT, anchor="mt")
    out.save(dest/"edge-comparison.png")


if __name__ == "__main__":
    compare(*map(Path, sys.argv[1:]))
