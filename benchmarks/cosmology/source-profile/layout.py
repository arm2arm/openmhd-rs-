"""Plot measured cell and birth-routing times by rank. Standard library only."""

from html import escape
import json
from pathlib import Path
import re

from measure import profile, require

HERE = Path(__file__).resolve().parent
WIDTH = 940
LABEL = "#192f46"
SUB = "#425a72"
CELL = "#087f75"
ROUTE = "#ce681e"


def chart():
    runs = json.loads((HERE / "evidence/runs.json").read_bytes())
    pieces = ['<svg xmlns="http://www.w3.org/2000/svg" width="940" height="688" '
              'viewBox="0 0 940 688" role="img" aria-labelledby="title desc">',
              '<title id="title">Thermal source time by rank at fixed cell count</title>',
              '<desc id="desc">Four MPI ranks each own 1024 gas cells. At eight ranks the even '
              'ranks have none, spending most of the time inside birth routing.</desc>',
              '<rect width="100%" height="100%" fill="white"/>',
              '<g font-family="DejaVu Sans,Arial,sans-serif">']

    def label(x, y, message, size=15, color=LABEL, weight=400, anchor="start"):
        pieces.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                      f'font-weight="{weight}" fill="{color}">{escape(str(message))}</text>')

    def box(x, y, w, h, color):
        pieces.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')

    label(30, 39, "Four gas partitions, up to eight MPI ranks", 26, weight=700)
    label(30, 67, "4,096 gas cells   ·   Two source steps   ·   One worker per rank", 16, SUB)
    for x, color, name in [(30, CELL, "Cell cooling and stellar draws"),
                           (347, ROUTE, "Birth routing, including waiting for other ranks")]:
        box(x, 87, 18, 14, color)
        label(x+26, 100, name)
    label(92, 136, "Rank", 14, SUB, 600, "end")
    label(184, 136, "Cells", 14, SUB, 600, "end")
    left, unit = 214, 515
    for i in range(5):
        x = left + unit * i * .3
        box(x, 150, 1, 456, "#dce5eb")
        label(x, 136, f"{i*.3:.1f} s", 14, SUB, anchor="middle")
    y = 173
    for n in (4, 8):
        key = f"profile{n}"
        text = runs[key]["progress"]
        profile(key, text)
        pairs = re.findall(r"^MPI_PHASE (\d+) 2 (\d+) \d+ \d+ \d+ \d+ \d+ (source cells|route births)$",
                           text, flags=re.MULTILINE)
        values = {(int(r), name): int(v) / 1e9 for r, v, name in pairs}
        for r in range(n):
            cells = (4*(r+1)//n - 4*r//n) * 1024
            a, b = values[r, "source cells"], values[r, "route births"]
            require(0 < a+b <= 1.2, "bar exceeds axes")
            if r == 0:
                label(30, y+5, f"{n}×", 16, LABEL, 700)
            label(92, y+5, r, anchor="end")
            label(184, y+5, f"{cells:,}", color=SUB, anchor="end")
            box(left, y-10, unit*a, 20, CELL)
            box(left+unit*a, y-10, unit*b, 20, ROUTE)
            label(905, y+5, f"{a+b:.3f} s", 14, SUB, anchor="end")
            y += 36
        if n == 4:
            box(30, y-1, WIDTH-60, 1, "#b9cad5")
            y += 24
    label(30, 640, "Bars sum two consecutive phases on each rank. They exclude gravity and checkpoint writes.", 15, SUB)
    label(30, 665, "These are single observations within jobs on REANA. They do not measure multi-node scaling.", 14, SUB)
    return "\n".join(pieces + ["</g>", "</svg>"])


if __name__ == "__main__":
    print(chart())
