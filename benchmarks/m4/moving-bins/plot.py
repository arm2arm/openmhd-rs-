"""Reproduce the static scientific figure from profile.json with Pycairo."""
import cairo
import json
from math import pi
from pathlib import Path
import sys

data = json.loads(Path(sys.argv[1]).read_bytes())
surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 2100, 1240)
ctx = cairo.Context(surface)
ctx.scale(2, 2)
ink = "142f40"
muted = "405c6a"
thin = "dbe4e8"
blue = "11698a"
red = "ae4927"


def color(c):
    ctx.set_source_rgb(*(v/255 for v in bytes.fromhex(c)))


def box(x, y, w, h, c):
    color(c)
    ctx.rectangle(x, y, w, h)
    ctx.fill()


def label(x, y, text, size=16, c=ink, align=0, bold=False):
    color(c)
    ctx.select_font_face("Helvetica", cairo.FONT_SLANT_NORMAL, int(bold))
    ctx.set_font_size(size)
    ctx.move_to(x-align*ctx.text_extents(text).x_advance, y)
    ctx.show_text(text)


def line(x, y, xx, yy, c, width=1.):
    color(c)
    ctx.set_line_width(width)
    ctx.move_to(x, y)
    ctx.line_to(xx, yy)
    ctx.stroke()


box(0, 0, 1050, 620, "ffffff")
label(34, 41, "Gas density rises where moving cells shrink", 29, bold=True)
label(35, 70, "8³ periodic gas cells    /    Plane-constrained Lloyd motion    /    Automatic CFL steps    /    t = 1/16", 17, muted)
line(35, 90, 1015, 90, thin)
label(35, 121, "Voronoi slice at z = 0.4375", 19, bold=True)
label(461, 121, "Change from initial density and cell volume", 19, bold=True)

ox, oy, side = 52, 151, 322
palette = ["b8dae7", "d7ebf3", "f7e3cf", "f2b686", "f2b686", "f7e3cf", "d7ebf3", "b8dae7"]
rho, vol = data["density"], data["volume"]
if sorted(set(round(q, 9) for q in rho)) != [round(rho[i], 9) for i in range(4)]:
    raise ValueError("unexpected density ordering")
for i in range(8):
    left, right = data["faces"][i:i+2]
    box(ox+side*left, oy, side*(right-left), side, palette[i])
    for y in data["y"]:
        color(ink)
        ctx.arc(ox+side*data["x"][i], oy+side*(1-y), 2.4, 0., 2*pi)
        ctx.fill()
for i, edge in enumerate(data["faces"]):
    x = ox+side*edge
    y = oy+side*i/8
    line(x, oy, x, oy+side, muted, 1)
    line(ox, y, ox+side, y, muted, 1)
for x, val in [(0, "0"), (0.5, "0.5"), (1, "1")]:
    label(ox+x*side, oy+side+22, val, 15, muted, 0.5)
    label(ox-10, oy+(1-x)*side+5, val, 15, muted, 1)
label(ox+side/2, 519, "x and y in box widths", 15, muted, 0.5)
label(35, 551, "Dots mark generators", 15, muted)
for i in range(4):
    x = 35+87*i
    box(x, 567, 15, 15, palette[i])
    label(x+20, 581, f"{rho[i]:.3f}", 15)
label(35, 603, "Density in code units", 14, muted)

box(462, 141, 15, 15, red)
label(487, 154, "Density", 16)
box(591, 141, 15, 15, blue)
label(616, 154, "Cell volume", 16)
left, right, zero, unit = 515, 1010, 324, 10.1
for t in range(-10, 11, 5):
    y = zero-unit*t
    line(left, y, right, y, thin if t else muted)
    label(left-11, y+5, f"{t:+d}%" if t else "0%", 15, muted, 1)
for i in range(8):
    x = left+(right-left)*data["x"][i]
    for j, value in enumerate([rho[i]-1., 512*vol[i]-1.]):
        h = unit*value*100
        box(x-17+j*18, min(zero, zero-h), 16, abs(h), [red, blue][j])
    if i in (0, 3, 4, 7):
        label(x-7, zero-unit*(rho[i]-1)*100+(-9 if rho[i]>1. else 19), f"{(rho[i]-1)*100:+.1f}", 14, ink, 0.5, True)
    label(x, 467, f"{data['x'][i]:.2f}", 14, muted, 0.5)
label((left+right)/2, 495, "Generator x and y in box widths", 15, muted, 0.5)
line(461, 519, 1015, 519, thin)
a, b, c, d = data["bins"][0]
if c or d or any(v != data["bins"][0] for v in data["bins"][:-1]) or data["bins"][-1] != [512, 0, 0, 0]:
    raise ValueError("unexpected clock history")
label(461, 550, f"{a} cells took one step while {b} took two", 18, bold=True)
label(461, 578, f"That split lasted {len(data['time'])-1} intervals. All 512 cells shared", 16, muted)
label(461, 599, "the short final step.", 16, muted)
surface.write_to_png(sys.argv[2])
