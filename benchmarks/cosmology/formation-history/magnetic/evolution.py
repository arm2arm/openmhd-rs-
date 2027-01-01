"""Render the verified eight-rank temperatures and adaptive short-gravity bins."""
import json
from math import ceil, log10
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

from radiation import require, sha


ROOT = Path(__file__).resolve().parent
INK, MUTED, RULE = "#132f40", "#476073", "#dce6ea"
COLD, UV, HALF, FOUR = "#205783", "#b74119", "#69b9b1", "#124e60"


def draw(budget, clocks):
    svg = ET.Element("svg", xmlns="http://www.w3.org/2000/svg", width="1160", height="550",
                     viewBox="0 0 1160 550", attrib={"font-family": "Arial, Helvetica, sans-serif"})
    ET.SubElement(svg, "title").text = "Temperatures and adaptive particle gravity near redshift four"
    ET.SubElement(svg, "desc").text = (
        "With synthetic UV, mass mean temperature rose at both resolutions, while median cell "
        "temperature rose in the smaller run and fell in the larger. Stacked columns show the "
        "percentage of dark particles assigned two or four gravity substeps at each gas interval.")
    def box(x, y, w, h, color):
        ET.SubElement(svg, "rect", x=str(x), y=str(y), width=str(w), height=str(h), fill=color)

    def label(x, y, value, size=16, color=INK, bold=False, align="start"):
        ET.SubElement(svg, "text", x=str(x), y=str(y), fill=color, attrib={
            "text-anchor": align, "font-size": str(size), "font-weight": "700" if bold else "400"
        }).text = value

    def dot(x, y, color):
        ET.SubElement(svg, "circle", cx=str(x), cy=str(y), r="7", fill=color, stroke="white")

    box(0, 0, 1160, 550, "#ffffff")
    label(32, 45, "Radiation and short-range gravity in a magnetic box", 29, bold=True)
    label(32, 77, "Eight MPI ranks   /   50 comoving Mpc/h   /   57.93 Myr from redshift four   /   1e-14 h G seed",
          17, MUTED)
    box(32, 97, 1096, 1, RULE)
    box(574, 120, 1, 368, RULE)
    label(32, 139, "Gas temperature at the final epoch", 21, bold=True)
    label(607, 139, "Dark particles on shorter steps", 21, bold=True)
    dot(40, 170, COLD)
    label(56, 176, "Zero UV", color=MUTED)
    dot(161, 170, UV)
    label(177, 176, "Synthetic UV with direct H/He rates", color=MUTED)
    for x, color, name in ((607, HALF, "Two substeps"), (780, FOUR, "Four substeps")):
        box(x, 162, 16, 15, color)
        label(x+24, 176, name, color=MUTED)

    def temperature_x(t):
        require(1000 <= t <= 100000, "temperature plot limits")
        return 192+132*(log10(t)-3)

    for t, tick in ((1000, "1k"), (3000, "3k"), (10000, "10k"), (30000, "30k"), (100000, "100k")):
        x = temperature_x(t)
        box(x, 215, 1, 215, RULE)
        label(x, 452, tick, 14, MUTED, align="middle")
    label(543, 212, "Change", 14, MUTED, align="end")
    label(324, 479, "Temperature (K, log scale)", 15, MUTED, align="middle")
    histories = [clocks["low-direct"]["rows"], clocks["eight-direct"]["rows"]]
    top = ceil(max(100*sum(r["dark"][1:])/sum(r["dark"]) for rows in histories for r in rows))
    require(top > 0, "subcycles")
    for i, (pre, mesh) in enumerate((("low-", "32³"), ("", "64³"))):
        y = 247+119*i
        label(32, y+25, mesh, 19, bold=True)
        for j, (key, name) in enumerate((("cell_median_K", "Cell median"), ("mass_mean_K", "Mass mean"))):
            line = y+42*j
            label(83, line+5, name, 15)
            a, b = [budget[pre+c][key] for c in ("zero", "direct")]
            x1, x2 = map(temperature_x, (a, b))
            ET.SubElement(svg, "line", x1=str(x1), y1=str(line-6), x2=str(x2), y2=str(line+6),
                          stroke="#7b93a1", attrib={"stroke-width": "3"})
            # Offset the two markers so even a small change remains visible.
            dot(x1, line-6, COLD)
            dot(x2, line+6, UV)
            label(543, line+5, f"{100*(b/a-1):+.1f}%", 15, bold=True, align="end")
        rows = histories[i]
        bottom = 300+126*i
        label(607, bottom-38, mesh, 19, bold=True)
        for tick in (0, top):
            yy = bottom-86*tick/top
            box(696, yy, 420, 1, RULE)
            label(683, yy+5, str(tick)+"%", 14, MUTED, align="end")
        left = 696
        for r in rows:
            bins = r["dark"]+[0, 0]
            require(len(r["dark"]) <= 3 and sum(bins) == (32 if i == 0 else 64)**3, "clock plot")
            end = 696+420*(r["a"]-.2)/.005
            require(end-left > 2, "visible interval")
            h, q = (86*100*n/(sum(bins)*top) for n in bins[1:3])
            box(left+1, bottom-h, end-left-2, h, HALF)
            box(left+1, bottom-h-q, end-left-2, q, FOUR)
            left = end
        require(rows[-1]["a"] == .205, "last clock epoch")
    for k in range(6):
        label(696+84*k, 452, f"{.2+.001*k:.3f}", 14, MUTED, align="middle")
    label(906, 479, "Scale factor for the direct UV run", 15, MUTED, align="middle")
    box(32, 500, 1096, 1, RULE)
    label(32, 530, "Each interval spans one gas and magnetic step. Only short-range collisionless gravity subcycles.",
          16, MUTED)
    return ET.tostring(svg, encoding="utf-8", xml_declaration=True)+b"\n"


if __name__ == "__main__":
    def load(name):
        return json.loads((ROOT/name).read_bytes())["cases"]
    result = draw(load("budget.json"), load("clocks.json"))
    output = ROOT/"evolution.svg"
    if sys.argv[1:] == ["--collect"]:
        output.write_bytes(result)
    else:
        require(len(sys.argv) == 1 and output.read_bytes() == result, "figure replay")
    print("FIGURE", sha(result))
