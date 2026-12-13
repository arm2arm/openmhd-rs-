"""Overlay analytical density on measured cell means and 33 generator outputs."""
import gzip
from math import pi
from pathlib import Path
import sys
import zipfile

import cairo
import numpy as np
from figure import drawing, ink, muted, thin, red, blue
import review_planar as planar


def draw(proof, filename):
    planar.replay(proof)
    report = planar.review.read(proof/"planar.json")
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2200, 1392)
    ctx = cairo.Context(surface)
    ctx.scale(2, 2)
    color, box, label, line = drawing(ctx)

    def curve(x, y, shade, width):
        color(shade)
        ctx.set_line_width(width)
        ctx.move_to(x[0], y[0])
        for a, b in zip(x[1:], y[1:]):
            ctx.line_to(a, b)
        ctx.stroke()

    def dot(x, y, shade):
        ctx.new_path()
        ctx.arc(x, y, 3.2, 0., 2*pi)
        color("ffffff")
        ctx.fill_preserve()
        color(shade)
        ctx.set_line_width(1.7)
        ctx.stroke()

    box(0, 0, 1100, 696, "ffffff")
    label(32, 43, "Wave and shock on a moving Voronoi mesh", 29, bold=True)
    label(33, 75, "64 × 4 × 4 gas cells    /    Two timestep levels    /    Periodic boundaries", 16, muted)
    line(32, 95, 1066, 95, thin)
    label(33, 130, "Gas density in code units", 18, bold=True)
    line(586, 124, 621, 124, ink, 2)
    label(630, 130, "Analytical solution", 16)
    dot(812, 124, blue)
    label(825, 130, "Computed cell average", 16)

    with zipfile.ZipFile(proof/"planar.zip") as data:
        for i, problem in enumerate(["wave", "sod"]):
            key = problem+"-mixed-64"
            record = report["cases"][key]
            raw = gzip.decompress(data.read(key+".gz"))
            planar.review.require(planar.review.sha(raw) == record["trace"], "changed stream")
            physical = planar.PlanarRows(row for row in raw.splitlines(keepends=True)
                                         if not row.startswith(b"bins "))
            frames, _ = planar.compare.load(physical, problem, 64)
            t = record["time"]
            name = "Sound wave at t = 1/8" if i == 0 else "Sod shock at t = 1/16"
            left = 75 + i*533
            right = left + 446
            label(left, 171, name, 18, bold=True)
            label(right, 171, f"L1 error  {100*record['relative_l1']:.4f}%", 15, muted, 1)
            lo, hi = ((0.88, 1.12) if i == 0 else (0., 1.10))
            def xp(x):
                return left+(right-left)*x
            def yp(y):
                return 380-188*(y-lo)/(hi-lo)
            for value in (np.linspace(0.9, 1.1, 5) if i == 0 else np.linspace(0, 1, 5)):
                line(left, yp(value), right, yp(value), thin)
                label(left-11, yp(value)+5, f"{value:.2f}", 14, muted, 1)
            x = np.linspace(0., 1., 3001)
            ref = planar.compare.wave(x, t) if i == 0 else planar.compare.sod(x, t)
            curve(xp(x), yp(ref), ink, 2)
            for cell in frames[-1]:
                dot(xp(cell[4] % 1.), yp(cell[6]), blue)
            for tick in np.linspace(0, 1, 5):
                label(xp(tick), 405, f"{tick:g}", 14, muted, 0.5)
            for tick, title in [(0, "Start"), (1, "End")]:
                y = 604-115*tick
                line(left, y, right, y, thin)
                label(left-11, y+5, title, 14, muted, 1)
            ctx.save()
            ctx.rectangle(left, 489, right-left, 115)
            ctx.clip()
            for j in range(64):
                for image in (-1., 0., 1.):
                    curve(xp(frames[:, j, 3]+image), 604-115*frames[:, j, 1]/t,
                          red if 16 <= j < 48 else blue, 1.45)
            ctx.restore()
            for tick in np.linspace(0, 1, 5):
                label(xp(tick), 630, f"{tick:g}", 14, muted, 0.5)
            label((left+right)/2, 666, "Position x in box widths", 16, muted, 0.5)
    line(32, 424, 1066, 424, thin)
    label(33, 461, "Generator paths through time", 18, bold=True)
    line(586, 455, 616, 455, blue, 2)
    label(625, 461, "512 local steps", 16)
    line(804, 455, 834, 455, red, 2)
    label(843, 461, "1,024 local steps", 16)
    surface.write_to_png(str(filename))


if __name__ == "__main__":
    draw(Path(sys.argv[1]), Path(sys.argv[2]))
