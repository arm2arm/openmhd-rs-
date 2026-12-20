"""Plot the measured changes within each round of the two Section 5.3 studies."""
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as xml

from rounds import observations, require

DEST = Path(__file__).with_name("paired-times.svg")
PANELS = (
    ("SM", "Owner-limited slopes", -10, 15),
    ("TH", "Trajectory halo", -10, 15),
    ("MT", "Tighter search", -55, -40),
    ("ST", "Slopes and tighter search", -55, -40),
)
INK, LABEL, BLUE, RUST = "#102d46", "#43586b", "#006998", "#b44114"


def render():
    values = {(a+b, n): d for n, a, b, _, _, d in observations()}
    require(set(values) == {(m, n) for m, *_ in PANELS for n in (4, 8)}, "comparison set")
    svg = xml.Element("svg", xmlns="http://www.w3.org/2000/svg", viewBox="0 0 1100 800",
                      width="1100", height="800", role="img")
    xml.SubElement(svg, "title").text = "Advance time changes in six rounds on each MPI layout"
    xml.SubElement(svg, "desc").text = (
        "Each mark shows 100 times the second advance time divided by the first, minus 100. "
        "Only the tighter search consistently reduces time on both layouts. "
        "The upper panels span −10 to +15 percent and the lower panels −55 to −40 percent."
    )
    xml.SubElement(svg, "rect", width="1100", height="800", fill="white")
    g = xml.SubElement(svg, "g", {"font-family": "DejaVu Sans, Arial, sans-serif"})

    def text(x, y, label, size=17, fill=LABEL, align="start", bold=False):
        xml.SubElement(g, "text", {"x": str(x), "y": str(y), "fill": fill,
                       "font-size": str(size), "text-anchor": align,
                       "font-weight": "bold" if bold else "normal"}).text = label

    def mark(n, x, y):
        if n == 4:
            xml.SubElement(g, "circle", cx=str(x), cy=f"{y:.3f}", r="6", fill=BLUE)
        else:
            xml.SubElement(g, "path", d=f"M{x} {y-8:.3f}l7 8-7 8-7-8z", fill=RUST)

    text(32, 38, "Change in advance time within a round", 26, INK, bold=True)
    text(32, 70, "Negative values indicate a shorter advance. Each marker represents one comparison.")
    for x, n in ((756, 4), (938, 8)):
        mark(n, x, 30)
        text(x+16, 36, f"{n} MPI × {8//n}", 18, INK, bold=True)
    for k, (modes, label, lo, hi) in enumerate(PANELS):
        x, y = 106 + (k % 2)*534, 169 + (k // 2)*330
        text(x-54, y-51, label, 22, INK, bold=True)
        text(x+402, y-51, " → ".join(modes), 20, LABEL, "end")
        text(x-54, y-22, "Median change")
        for tick in range(lo, hi+1, 5):
            pos = y + 196*(hi-tick)/(hi-lo)
            xml.SubElement(g, "line", x1=str(x), x2=str(x+402), y1=f"{pos:.3f}",
                           y2=f"{pos:.3f}", stroke="#526778" if tick == 0 else "#ccd8e1")
            text(x-13, round(pos)+6, f"{tick}%".replace("-", "−"), 16, LABEL, "end")
        for n, offset, color in ((4, 126, BLUE), (8, 283, RUST)):
            changes = values[modes, n]
            require(len(changes) == 6 and all(lo <= d <= hi for d in changes), "axes and rounds")
            mark(n, x+offset, y-28)
            text(x+offset+15, y-22, f"{median(changes):+.1f}%".replace("-", "−"),
                 18, color, bold=True)
            for i, d in enumerate(changes):
                mid = x+31+68*i
                mark(n, mid+(-8 if n == 4 else 8), y+196*(hi-d)/(hi-lo))
                if n == 4:
                    text(mid, y+222, str(i+1), 16, LABEL, "middle")
        text(x+201, y+248, "Round", 16, INK, "middle")
    text(550, 783, "8³ Lloyd shear   ·   14 ticks   ·   The vertical scale changes between rows.",
         17, LABEL, "middle")
    xml.indent(svg)
    return xml.tostring(svg, encoding="utf-8") + b"\n"


if __name__ == "__main__":
    DEST.write_bytes(render())
