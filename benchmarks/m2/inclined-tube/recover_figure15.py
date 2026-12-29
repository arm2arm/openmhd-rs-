#!/usr/bin/env python3
"""Extract the original vector panels and calibrated path vertices from arXiv v1."""
import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
import tarfile

import pymupdf as pdf

from figure15 import PAPER, PDF_SHA, read

PANELS = {
    "B2": ("c9acf55dd13fe0767c5308ca52f4c3082dab5b27bc8e2879c283314856179851", "Im55", 95),
    "Bz": ("659674c057acd2d213fa8e7910cbf4655d2ff9dfff40da27d7d9fbb17e39e9ba", "Im56", 90),
}
PATTERNS = ("[ 1.13386 2.83465 ] 0", "[ 5.6693 2.83465 1.41733 2.83465 ] 0",
            "[ 5.6693 5.6693 ] 0", "[] 0")
TITLE = "Figure 15 · Oblique 3D flux tube advection"
CREDIT = "Volker Springel, Alexander C. Mayer and Rüdiger Pakmor (2026)"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def vertices(panel, drawings):
    energy = panel == "B2"
    axis = drawings[0]["rect"]
    top, bottom = (48, 45) if energy else (46, 45)
    ya, yb = (drawings[i]["rect"].y0 for i in (top, bottom))
    for j, index in enumerate(range(82, 92 if energy else 90, 2)):
        moving = index == 90
        curve = drawings[index]
        if moving:
            require(curve["color"] == (1, 0, 0) and len(curve["items"]) == 1
                    and curve["rect"].y0 == curve["rect"].y1 == ya, "moving energy line")
        else:
            legend = drawings[index+1]
            require(curve["color"] == (0, 0, 1) and len(legend["items"]) == 1
                    and all(curve[k] == legend[k] for k in ("color", "width", "dashes"))
                    and legend["dashes"] == PATTERNS[j], "legend mismatch")
        items = curve["items"]
        require(all(kind == "l" and q.x > p.x for kind, p, q in items)
                and all(a[2] == b[1] for a, b in zip(items, items[1:])), "disconnected trace")
        points = [items[0][1]] + [line[2] for line in items]
        require((points[0].x == axis.x0 if energy else points[0].y == axis.y0)
                and (points[-1].y == axis.y0 if energy and j == 0 else points[-1].x == axis.x1),
                "unexpected clipping boundary")
        for n, point in enumerate(points):
            t = (point.x-axis.x0)/axis.width
            f = (point.y-ya)/(yb-ya)
            y = 1-0.15*f if energy else 10**(-2-f)
            kind = "border" if point.y == axis.y0 else "vertex"
            yield (panel, "moving" if moving else "fixed", "" if moving else 16 << j,
                   index, n, kind, t, y, point.x, point.y)


def page_readings(paper, out, rows):
    """Check page estimates against standalone panels in the printed axis scales."""
    readings = []
    for side in (16, 32, 64, 128):
        record = read(paper, side)
        for key, panel in (("energy_over_initial", "B2"), ("mean_abs_axial_over_initial_rms", "Bz")):
            points = [(row[6], row[7]) for row in rows if row[:3] == (panel, "fixed", side)]
            for sample in record[key]["readings"]:
                t = sample["time"]
                edge = next(((p, q) for p, q in zip(points, points[1:]) if p[0] <= t <= q[0]), None)
                require(edge is not None, "page position outside source path")
                (a, y), (b, z) = edge
                f = (t-a)/(b-a)
                value = y+f*(z-y) if panel == "B2" else y*(z/y)**f
                low, high = sample["reading_range"]
                require(low <= value <= high, "page and source panel disagree")
                readings.append((panel, "fixed", side, t, sample["estimate"], low, high))
        (out/f"measurements-{side}.json").write_text(json.dumps(record, indent=2, allow_nan=False)+"\n")
    require(len(readings) == 38, "incomplete page measurements")
    with (out/"readings.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["panel", "mesh", "N", "t", "estimate", "lower_stroke", "upper_stroke"])
        writer.writerows(readings)


def recover(paper, source, out):
    out.mkdir(exist_ok=True, parents=True)
    require(sha256(paper.read_bytes()).hexdigest() == PDF_SHA, "wrong v1 paper")
    rows = []
    with pdf.open(paper) as full, tarfile.open(source) as archive, pdf.open() as figure:
        page = full[26]
        require("Figure 15." in page.get_text(), "incorrect page")
        objects = {name: xref for xref, name, *_ in page.get_xobjects()}
        # Keep the authors' side-by-side sizes and gap as placed on page 27.
        step = 269.296 / 0.60846
        layout = figure.new_page(width=396+step, height=311)
        for pos, (panel, (digest, name, count)) in enumerate(PANELS.items()):
            filename = f"flux_loop_3d_{panel}.pdf"
            raw = archive.extractfile("plots/"+filename).read()
            require(sha256(raw).hexdigest() == digest, "wrong source panel")
            with pdf.open(stream=raw, filetype="pdf") as document:
                original = document[0]
                require(len(document) == 1 and original.rect == pdf.Rect(0, 0, 396, 311)
                        and original.read_contents() == full.xref_stream(objects[name]),
                        "source panel differs from printed panel")
                drawings = original.get_drawings()
                require(len(drawings) == count, "unexpected drawing inventory")
                rows.extend(vertices(panel, drawings))
                x = pos*step
                layout.show_pdf_page(pdf.Rect(x, 0, x+396, 311), document, 0)
                original.get_pixmap(matrix=pdf.Matrix(3, 3)).save(out/(panel+".png"))
            (out/filename).write_bytes(raw)
        require(len(rows) == 495, "unexpected vertex count")
        # PyMuPDF assigns random resource names. Name only our two wrappers
        # deterministically and leave the authors' content streams untouched.
        wrappers = [obj for obj in layout.get_xobjects() if obj[2] == 0]
        streams = layout.get_contents()
        require(len(wrappers) == len(streams) == 2, "unexpected form inventory")
        resources = []
        for panel, stream in zip(PANELS, streams):
            command = figure.xref_stream(stream)
            (form,) = [xref for xref, name, *_ in wrappers if f"/{name} Do".encode() in command]
            resources.append(f"/{panel} {form} 0 R")
            figure.update_stream(stream, f"q /{panel} Do Q".encode())
        figure.xref_set_key(layout.xref, "Resources", "<< /XObject << "+" ".join(resources)+" >> >>")
        figure.set_metadata(dict(title=TITLE, author=CREDIT, subject=PAPER+"#page=27 · CC BY 4.0"))
        figure.save(out/"figure-15.pdf", garbage=4, deflate=True, no_new_id=True)
        layout.get_pixmap(matrix=pdf.Matrix(4, 4)).save(out/"figure-15.png")
    with (out/"figure-15.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["panel", "mesh", "N", "panel_path", "point", "kind", "t", "ratio",
                         "x_pt_from_left", "y_pt_from_top"])
        writer.writerows(rows)
    page_readings(paper, out, rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paper", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    recover(options.paper, options.source, options.output)
