"""Additional descriptive reduction of measured, nested MPI payload counters."""
from html import escape
import json
from pathlib import Path

from replay import report, require

HERE = Path(__file__).resolve().parent


def payloads():
    paired = report()["comparisons"]
    tables = [json.loads((d / "evidence/runs.json").read_bytes()) for d in (HERE.parent, HERE)]
    for ranks in (2, 4):
        name = f"launch{ranks}"
        rows = []
        for version, data in zip(("before", "after"), tables, strict=True):
            lines = [s.split(maxsplit=9) for s in data[name]["progress"].splitlines()
                     if s.startswith("MPI_PHASE ") and s.endswith(" source step")]
            require(len(lines) == ranks and all(int(row[2]) == 2 for row in lines), "source phases")
            sent = sum(int(row[6]) for row in lines) * 8
            wind = paired[name][version]["sent_bytes"]
            require(sent > wind > 0, "nested bytes")
            rows.append((sent, wind))
        require(rows[0][0] - rows[0][1] == rows[1][0] - rows[1][1], "other source traffic")
        yield ranks, rows


def chart():
    ink, gray = "#182f48", "#41596f"
    other, wind = "#567691", "#007f72"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="968" height="450" viewBox="0 0 968 450" '
        'role="img" aria-labelledby="heading details">',
        '<title id="heading">Bytes sent during the two source steps</title>',
        '<desc id="details">Resolving local wind pairs before exchange reduces the wind portion '
        'of outgoing payload. All other source step bytes agree at each rank count.</desc>',
        '<rect width="968" height="450" fill="white"/>',
        '<g font-family="DejaVu Sans,Arial,sans-serif">',
    ]

    def text(x, y, msg, size=15, color=ink, weight=400, anchor="start"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{escape(str(msg))}</text>')

    def bar(x, y, width, height, color):
        svg.append(f'<rect x="{x:.3f}" y="{y}" width="{width:.3f}" height="{height}" fill="{color}"/>')

    text(32, 39, "How much of the MPI traffic comes from wind pairing?", 25, weight=700)
    text(32, 67, "Two source steps   ·   4,096 gas cells   ·   4,092 pairs   ·   One worker per rank", 16, gray)
    for x, label, color in [(32, "Other source step work", other), (295, "Wind pairing", wind)]:
        bar(x, 91, 20, 15, color)
        text(x+30, 104, label)
    text(925, 104, "Wind share", 15, gray, 700, "end")
    for tick in range(0, 61, 10):
        x = 172 + tick*9
        bar(x, 136, 1, 237, "#dce6ef")
        text(x, 131, str(tick), 13, gray, anchor="middle")
    for group, (ranks, rows) in enumerate(payloads()):
        y = 172 + group * 120
        text(32, y, f"{ranks} ranks", 16, ink, 700)
        for i, (sent, paired) in enumerate(rows):
            at = y + i * 48
            text(157, at, ("Before", "After")[i], 15, gray, anchor="end")
            width = (sent - paired)*9e-6
            bar(172, at-20, width, 29, other)
            bar(172+width, at-20, paired*9e-6, 29, wind)
            text(round(182+sent*9e-6), at, f"{sent/1e6:.2f} MB", 14)
            text(925, at, f"{100*paired/sent:.1f}%", 18, ink, 700, "end")
    text(32, 399, "After the change, each rank settles independent local pairs before exchanging offers across its boundary.", 15)
    text(32, 426, "Outgoing payload across ranks, in decimal MB. Excludes reductions, protocol overhead and checkpoint I/O.", 14, gray)
    return "\n".join(svg + ["</g></svg>"])


if __name__ == "__main__":
    print(chart())
