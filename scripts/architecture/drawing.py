"""Shared vector drawing primitives for the SVG plates and the printable atlas."""
from html import escape
from math import hypot

from reportlab.lib.colors import HexColor
from reportlab.pdfbase.pdfmetrics import stringWidth

W, H = 1600, 1100
INK = "#112c3d"
DARK = "#0c2638"
TEXT = "#28465a"
SOFT = "#506879"
LINE = "#cfdae1"
PAPER = "#f6f9fa"
WHITE = "#ffffff"
BLUE = "#215caf"
TEAL = "#006c66"
PURPLE = "#6b499e"
ORANGE = "#a34a15"
SLATE = "#3e5e76"
ACCENT = "#74e1c4"
TINT = {BLUE: "#eaf1ff", TEAL: "#e1f4ef", PURPLE: "#f0eafa",
        ORANGE: "#fceee4", SLATE: "#e8eff4"}
FONTS = {"r": "Helvetica", "b": "Helvetica-Bold", "m": "Courier", "c": "Courier-Bold"}


class Plate:
    """Draw in top-left coordinates in both output formats, using the same metrics."""
    def __init__(self, pdf, num, title, caption, version):
        self.p = pdf
        self.svg = [f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg" '
                    f'role="group" aria-label="{escape(title)}"><title>{escape(title)}</title>']
        pdf.bookmarkPage("p"+str(num))
        pdf.addOutlineEntry(title, "p"+str(num))
        self.rect(0, 0, W, H, PAPER)
        self.rect(0, 0, W, 142, DARK)
        self.rect(0, 0, 11, 142, ACCENT)
        self.text(54, 41, "OPENMHD-RS     /     SOFTWARE ARCHITECTURE", 17, ACCENT, "c")
        self.text(52, 94, title, 46, WHITE, "b")
        self.text(54, 123, caption, 19, "#d0e2e8", "r", 1260)
        self.text(1544, 43, f"{num:02d}", 25, WHITE, "c", align="end")
        self.text(1544, 94, "RUST 2024", 17, ACCENT, "c", align="end")
        self.text(1544, 122, version, 17, WHITE, "m", align="end")
        self.line([(54, 1047), (1546, 1047)], LINE, 1.5)

    def rect(self, x, y, w, h, color=WHITE, radius=0, border=None):
        stroke = f' stroke="{border}" stroke-width="1.5"' if border else ""
        self.svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                        f'fill="{color}"{stroke}/>')
        p = self.p
        p.setFillColor(HexColor(color))
        if border:
            p.setStrokeColor(HexColor(border))
            p.setLineWidth(1.5)
        p.roundRect(x, H-y-h, w, h, radius, stroke=int(bool(border)), fill=1)

    def line(self, pts, color=SLATE, width=2, arrow=False):
        self.svg.append('<polyline points="' + " ".join(f"{x},{y}" for x, y in pts)
                        + f'" fill="none" stroke="{color}" stroke-width="{width}" '
                          'stroke-linecap="round" stroke-linejoin="round"/>')
        p = self.p
        p.setStrokeColor(HexColor(color))
        p.setLineJoin(1)
        p.setLineCap(1)
        p.setLineWidth(width)
        p.lines([(x, H-y, a, H-b) for (x, y), (a, b) in zip(pts, pts[1:])])
        if arrow:
            (a, b), (x, y) = pts[-2:]
            length = hypot(x-a, y-b)
            dx, dy = (x-a)/length, (y-b)/length
            self.line([(x-9*dx+5*dy, y-9*dy-5*dx), (x, y),
                       (x-9*dx-5*dy, y-9*dy+5*dx)], color, width)

    def text(self, x, y, s, size=20, color=INK, face="r", limit=0, align="start"):
        s = str(s)
        s.encode("cp1252")
        font = FONTS[face]
        measured = stringWidth(s, font, size)
        if limit and measured > limit:
            size = round(size*limit/measured, 2)
            if size < 12:
                raise ValueError(f"Oversize text ({size}) {s!r}")
            measured = stringWidth(s, font, size)
        left = x - {"start": 0, "middle": .5, "end": 1}[align]*measured
        if left < 0 or left+measured > W+0.1 or y > H:
            raise ValueError(f"Outside plate {s!r}")
        fam = "monospace" if face in ("m", "c") else "Arial,Helvetica,sans-serif"
        weight = 700 if face in ("b", "c") else 400
        self.svg.append(f'<text x="{x}" y="{y}" fill="{color}" font-family="{fam}" '
                        f'font-size="{size}" font-weight="{weight}" text-anchor="{align}" '
                        f'xml:space="preserve">{escape(s)}</text>')
        p = self.p
        p.setFillColor(HexColor(color))
        p.setFont(font, size)
        p.drawString(left, H-y, s)

    def start(self, key, title=None):
        self.svg.append(f'<g data-key="{escape(key)}" role="button" tabindex="0" '
                        f'aria-label="Explore {escape(key)}"><title>{escape(title or key)}</title>')

    def end(self):
        self.svg.append("</g>")

    def section(self, x, y, label, color=SLATE):
        self.text(x, y, label.upper(), 17, color, "c")

    def finish(self, note, legend):
        self.text(54, 1079, note, 17, SOFT, "r", 1080)
        self.text(1546, 1079, legend, 16, SLATE, "c", 393, "end")
        self.p.showPage()
        return "".join(self.svg) + "</svg>"
