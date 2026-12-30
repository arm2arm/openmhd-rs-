"""Plot measured small-mode gas growth and the finite-volume diagnostic as an SVG."""
from html import escape
import json
from pathlib import Path
import sys

from motion import PROFILES, require

INK = "#162c40"
GRAY = "#51677a"
MOVE = "#006c68"
FIX = "#3358a0"
BOUND = "#aa4815"


def chart(results):
    profiles = [name for name in PROFILES if name in results]
    labels = {"linear": "Limited linear", "compact": "Compact HLLD", "product": "Product HLLD",
              "half": "Product, ε = 1/32"}
    height = 292+154*len(profiles)
    elements = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="{height}" '
                f'viewBox="0 0 1040 {height}" role="img" aria-labelledby="heading desc">',
                '<title id="heading">Final gas growth error in the expanding two-fluid mode</title>',
                '<desc id="desc">The original decision uses mass-weighted centroid growth. '
                'Diamonds show what the integral over moving cells would give.</desc>',
                '<rect width="100%" height="100%" fill="#ffffff"/>',
                '<g font-family="Helvetica,Arial,sans-serif">']
    put = elements.append

    def text(x, y, value, size=16, color=INK, bold=False, align="start"):
        weight = 700 if bold else 400
        put(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
            f'fill="{color}" font-weight="{weight}">{escape(value)}</text>')

    def line(x1, y1, x2, y2, color, width=1, dash="none"):
        put(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" '
            f'stroke-width="{width}" stroke-dasharray="{dash}"/>')

    def symbol(kind, x, y):
        if kind == 0:
            put(f'<rect x="{x-6}" y="{y-6}" width="12" height="12" fill="{FIX}"/>')
        if kind == 1:
            put(f'<circle cx="{x}" cy="{y}" r="6.8" fill="{MOVE}"/>')
        if kind == 2:
            put(f'<path d="M{x},{y-6} l6,6 -6,6 -6,-6 z" fill="white" stroke="{GRAY}" stroke-width="2"/>')

    text(32, 34, "OPENMHD-RS     /     C2     /     8³ GAS CELLS + 8³ DARK PARTICLES", 14, GRAY, True)
    text(32, 79, "How accurately does the gas compression grow?", 33, bold=True)
    text(32, 111, "Relative error against the two-fluid prediction after 64 steps, from a = 0.25 to 0.3125", 18, GRAY)
    for i, (x, label) in enumerate([(39, "Fixed centroids"), (249, "Moving centroids"), (470, "Moving integral")]):
        symbol(i, x, 146)
        text(x+16, 151, label, 16)
    line(715, 146, 745, 146, BOUND, 2, "6 4")
    text(755, 151, "2% acceptance limit", 16, BOUND)
    x0 = 223
    width = 126
    xend = x0+4.5*width
    col = [843, 919, 996]
    top, bottom = 205, height-80
    for j in range(len(profiles)):
        y = top+j*154
        put(f'<rect x="22" y="{y}" width="990" height="144" rx="8" fill="#f3f6f9"/>')
    for i in range(5):
        x = x0+i*width
        line(x, top, x, bottom, BOUND if i == 2 else "#d7dfe7", 1.8 if i == 2 else 1,
             "6 4" if i == 2 else "none")
        text(x, 191, f"{i}%", 15, BOUND if i == 2 else GRAY, i == 2, "middle")
    for x, label in zip(col, ["Fixed", "Moving", "Integral"]):
        text(x, 191, label, 15, GRAY, True, "end")
    for j, profile in enumerate(profiles):
        methods = PROFILES[profile]
        cases = results[profile]["cases"]
        y = top+j*154
        text(38, y+28, labels[profile], 19, bold=True)
        for k, field in enumerate(("zero", "guide")):
            cy = y+62+48*k
            text(38, cy+5, ["Zero field", "Guide field"][k], 16, GRAY)
            a, b = [cases[m+"-warm-"+field+"-8-64"] for m in methods]
            values = [100*a["growth_error"], 100*b["growth_error"], 100*abs(b["integral"]/b["target"]-1)]
            for i, (value, x) in enumerate(zip(values, col)):
                pos = x0+width*value
                require(x0 <= pos <= xend, "error outside plot range")
                dy = [-10, 0, 10][i]
                line(x0, cy+dy, pos, cy+dy, [FIX, MOVE, "#9aabb8"][i], 1.8)
                symbol(i, pos, cy+dy)
                text(x, cy+5, f"{value:.2f}%", 16, [FIX, MOVE, GRAY][i], i == 1, "end")
    text(32, height-45, "Both centroid measurements must pass at both clock settings. The integral is diagnostic.", 16, INK)
    text(32, height-19, "Periodic, planar compression. These runs use synchronized gravity and no star formation.", 15, GRAY)
    put("</g></svg>")
    return "\n".join(elements)+"\n"


if __name__ == "__main__":
    sys.stdout.write(chart(json.loads(Path(sys.argv[1]).read_bytes())))
