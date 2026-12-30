"""Plot the measured C2 signed residuals with spacing by absolute value."""
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE/"comparison.json").read_bytes())["cases"]
ROWS = [("static-offset-zero", "Static, zero field"),
        ("static-offset-guide", "Static, guide"),
        ("expanding-offset-zero", "Expanding, zero field"),
        ("expanding-offset-guide", "Expanding, guide"),
        ("expanding-axes-guide", "Three-axis guide")]
INK, LABEL, OLD, NEW = "#152e42", "#4d6270", "#b65120", "#006e6a"


def text(x, y, string, size=17, fill=INK, weight=400, anchor="start"):
    return (f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
            f'fill="{fill}" font-weight="{weight}">{escape(string)}</text>')


def loc(value):
    log = math.log10(abs(value))
    if not -13 <= log <= -9:
        raise ValueError("outside plot")
    return 256+112*(log+13)


def value(v):
    return f"{1e12*v:+.3g}".replace("-", "−")


def plot():
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="750" height="399" '
           'viewBox="0 0 1000 532" role="img" aria-labelledby="title description">',
           '<title id="title">Energy residual after four moving-volume steps</title>',
           '<desc id="description">Logarithmic horizontal distance indicates the absolute '
           'residual. All original residuals are positive and all new ones negative.</desc>',
           '<rect width="1000" height="532" fill="#ffffff"/>',
           '<g font-family="Helvetica, Arial, sans-serif">',
           text(34, 43, "Energy balance after four moving-volume steps", 29, INK, 700),
           text(34, 74, "27 gas cells and 27 dark particles in a periodic cube   ·   Drift time 1/1024", 18, LABEL),
           text(34, 119, "Initial flow", 16, LABEL, 600),
           text(480, 119, "Absolute residual in box units", 16, LABEL, 600, "middle"),
           text(805, 119, "Signed  × 10⁻¹²", 16, LABEL, 600, "middle"),
           text(964, 119, "Ratio", 16, LABEL, 600, "end")]
    for j in range(5):
        y = 163+j*53
        if j % 2 == 0:
            out.append(f'<rect x="22" y="{y-25}" width="956" height="50" rx="4" fill="#f3f6f7"/>')
    for j, k in enumerate(("⁻¹³", "⁻¹²", "⁻¹¹", "⁻¹⁰", "⁻⁹")):
        x = 256+j*112
        out.append(f'<path d="M{x} 138 V400" stroke="#cfdbdf" stroke-width="1.5"/>')
        out.append(text(x, 425, "10"+k, 18, LABEL, anchor="middle"))
    for j, (key, name) in enumerate(ROWS):
        y = 163+j*53
        old, new = (DATA[key+"-4-"+kind]["defect"] for kind in ("kick", "work"))
        a, b = loc(old), loc(new)
        out.extend([text(34, y+6, name, 18),
                    f'<path d="M{a:.2f} {y} H{b:.2f}" stroke="#98adb8" stroke-width="3"/>',
                    f'<circle cx="{a:.2f}" cy="{y}" r="7" fill="{OLD}"/>',
                    f'<rect x="{b-7:.2f}" y="{y-7}" width="14" height="14" fill="{NEW}"/>',
                    text(796, y+6, value(old), 17, OLD, 600, "end"),
                    text(881, y+6, value(new), 17, NEW, 600, "end"),
                    text(964, y+6, f"{abs(old/new):,.0f}×", 18, INK, 600, "end")])
    out.extend([f'<circle cx="41" cy="464" r="7" fill="{OLD}"/>',
                text(59, 470, "Kinetic work", 18, OLD, 600),
                f'<rect x="235" y="457" width="14" height="14" fill="{NEW}"/>',
                text(259, 470, "Volume and face work", 18, NEW, 600),
                text(964, 470, "Ratio of absolute residuals", 17, LABEL, anchor="end"),
                text(34, 507, "The remaining discrepancy tracks the particle–mesh work on dark matter.", 18, LABEL),
                "</g></svg>"])
    return "\n".join(out)


if __name__ == "__main__":
    print(plot())
