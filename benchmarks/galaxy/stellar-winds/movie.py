#!/usr/bin/env python3
"""Draw stills or a sequence of the actual snapshots. See README.md."""
from argparse import ArgumentParser
import csv
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from measure import CASES, picture
from light import Disc, model
from starlight import project, display
from drawing import deposit, label, ruler, INK, SOFT, DIM, GOLD, OUT, IN, NIGHT, CUT, GRID


def compose(rgb):
    return Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))


FAST = "#dba1ff"


def edge(gas, isolate):
    # Keep one physical aspect ratio. A blue or red patch is selected by
    # measured velocity relative to the bulge, with no tracking of kicked gas.
    x, y, z, _, _, vz, mass, _, rate, _ = gas.T
    normal = np.sign(z) * vz
    inside = np.hypot(x, y) < 15

    def project(values, blur):
        return deposit(x[inside], z[inside], values[inside], 1200, 410, 40, blur)

    if isolate:
        # Velocities apply to real cell centres. Render only the selected
        # component, even when another cell in the same pixel is falling in.
        moderate = project(mass*((normal > 20) & (normal <= 50)), .072)
        fast = project(mass*(normal > 50), .072)
        rgb = np.zeros((410, 1200, 3)) + [4, 10, 20]
        for layer, colour in ((moderate, [247, 91, 48]), (fast, [191, 118, 255])):
            level = np.clip(np.log1p(layer/2e4)/5., 0, 1)
            rgb += level[..., None]*colour
        light = np.clip(np.arcsinh(project(rate, .07)/.04) / 3.8, 0, 1)
        return compose(rgb*(1 - light[..., None]) + light[..., None]*[255, 202, 81])
    column = project(mass, .10)
    outward = project(mass*(normal > 20), .10)
    inward = project(mass*(normal < -20), .10)
    sfr = project(rate, .07)
    base = np.clip(np.log1p(column/3e5) / 9.2, 0, 1)
    rgb = [4, 10, 20] + base[..., None]*[105, 121, 165]
    for layer, colour in ((inward, [19, 151, 196]), (outward, [241, 68, 34])):
        level = np.clip(np.log1p(layer/2e5)/5.5, 0, 1)
        rgb += level[..., None]*colour
    light = np.clip(np.arcsinh(sfr/.020) / 3.0, 0, 1)
    rgb = rgb*(1 - .9*light[..., None]) + light[..., None]*[255, 202, 81]
    return compose(rgb)


def vectors(draw, gas, x0, y0):
    """Mass-weighted vertical velocity in 1.5 by 1 kpc bins, excluding the plane."""
    x, y, z, _, _, vz, mass = gas[:, :7].T
    inside = (np.hypot(x, y) < 15) & (abs(z) >= .5)
    bins = (np.arange(-15., 15.1, 1.5), np.arange(-4.5, 4.6))

    def summed(weight):
        return np.histogram2d(x[inside], z[inside], bins=bins, weights=weight[inside])[0]

    total = summed(mass)
    speed = summed(mass*vz)/np.maximum(total, 1.)
    for i, j in np.argwhere((total >= 1e4) & (abs(speed) > 20)):
        cx = x0 + round(40*(1.5*i+.75))
        cz = j - 4
        if (i == 19 and abs(cz) == 1) or (i < 4 and abs(cz) == 4):
            continue  # leave room for scale labels
        cy = y0 + 205 - 40*cz
        v = speed[i, j]
        length = int(np.clip(round(abs(v)*.23), 8, 34))
        tip = cy - np.sign(v)*length//2
        tail = cy + np.sign(v)*length//2
        colour = OUT if v*cz > 0 else IN
        for line, width in ((NIGHT, 5), (colour, 2)):
            draw.line((cx, tail, cx, tip), fill=line, width=width)
            draw.line([(cx-4, tip+6*np.sign(v)), (cx, tip), (cx+4, tip+6*np.sign(v))],
                      fill=line, width=width, joint="curve")


def frame(root, number, catalogues, isolate):
    image = Image.new("RGB", (1920, 1080), NIGHT)
    draw = ImageDraw.Draw(image)
    title = "Gas moving away from the disc" if isolate else "Star formation and vertical gas flow"
    counts = {np.count_nonzero(c.tag == 1) for c in catalogues.values()}
    if len(counts) != 1:
        raise ValueError("unmatched initial disc counts")
    if counts == {400000}:
        title += "   /   5× sample"
    label(draw, (34, 24), title, 42, bold=True)
    label(draw, (36, 82), "Mock HST starlight in V, B, U    /    Edge-on gas in the same galaxy    /    Fixed viewing axes",
          22, SOFT)
    label(draw, (1880, 24), f"{number*5} Myr", 42, INK, True, "rt")
    label(draw, (1880, 82), "Time since start", 21, DIM, anchor="rt")
    draw.line((36, 125, 1884, 125), fill=GRID, width=3)
    draw.line((36, 125, 36 + round(1848*number/100), 125), fill=GOLD, width=3)
    for k, case in enumerate(("kinetic", "thermal")):
        d = root / case
        time, gas, star = picture(d / f"frame-{number:04d}.bin")
        with (d / "columns.tsv").open() as f:
            names = next(csv.reader(f, delimiter="\t"))
        row = dict(zip(names, map(float, (d / f"row-{number:04d}.tsv").read_text().split()), strict=True))
        if abs(.005*number - time) > 1e-10 or time != row["gyr"]:
            raise ValueError(f"{case}: unmatched time")
        y = 148 + 424*k
        x, flux = catalogues[case].at(time, star)
        light = display(project(x, flux, 410, 410, 25, 1, adaptive=False))
        image.paste(light, (34, y))
        image.paste(edge(gas, isolate), (456, y))
        for x, name in ((51, "FACE-ON   /   STARS"), (476, "EDGE-ON   /   GAS")):
            label(draw, (x, y+18), name, 18, SOFT, True, shadow=True)
        for z in (-1, 1):
            line = y + 205 - 40*z
            for x in range(458, 1568, 21):
                draw.line((x, line, x+8, line), fill="#a5b2bf", width=1)
            label(draw, (1643, line), f"{z:+} kpc".replace("-", "−"), 16,
                  SOFT, anchor="rm", shadow=True)
        if not isolate:
            vectors(draw, gas, 456, y)
        ruler(draw, 52, y+390, 82, "5 kpc")
        ruler(draw, 476, y+390, 200, "5 kpc")
        left = 1668
        draw.rectangle((left, y, 1886, y+409), fill=CUT)
        label(draw, (left+15, y+21), ("With winds", "Thermal only")[k], 23, INK, True)
        label(draw, (left+15, y+61), ("25% kinetic", "0% kinetic")[k], 19, SOFT)
        for line, (title, value, colour) in enumerate((
                ("SFR", row["sfr"], GOLD), ("Out at ±1 kpc", row["up"] + row["down"], OUT),
                ("Out >50 km/s", row["fast"], FAST) if isolate else ("In at ±1 kpc", row["in"], IN))):
            yy = y + 106 + line*98
            draw.line((left+15, yy-9, left+202, yy-9), fill=GRID)
            label(draw, (left+15, yy+4), title, 19, colour, True)
            text = "<0.001" if 1.e-10 < value < .001 else f"{value:.3f}" if value < .1 else f"{value:.2f}"
            label(draw, (left+14, yy+34), text, 32, INK, True)
    keys = ((329, OUT, "20–50 km/s"), (625, FAST, "Above 50 km/s")) if isolate else (
        (329, OUT, "Away from disc"), (625, IN, "Toward disc"))
    for x, colour, key in ((36, GOLD, "Star formation"), *keys):
        draw.ellipse((x, 1019, x+18, 1037), fill=colour)
        label(draw, (x+31, 1018), key, 21, INK)
    note = "Only outward vertical speeds above 20 km/s" if isolate else "Gas colours and arrows above 20 km/s vertically"
    label(draw, (885, 1018), note, 20, SOFT)
    label(draw, (1886, 1018), "Rates in solar masses per year", 20, SOFT, anchor="rt")
    return image


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("filters", type=Path)
    parser.add_argument("--outward", action="store_true")
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--last", type=int, default=100)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    light = model(args.filters)
    discs = {c: Disc(args.root / c / "restart.bin", light) for c in CASES}
    for i in range(args.first, args.last+1):
        output = frame(args.root, i, discs, args.outward)
        output.save(args.output / f"disc-{i:04d}.png", compress_level=2)
