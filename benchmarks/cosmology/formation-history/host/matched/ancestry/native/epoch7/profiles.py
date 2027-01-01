"""Cross-code comparison on identical physical radii."""
from hashlib import sha256
import json
from math import ceil, floor
from pathlib import Path
from statistics import median

from cosmic_groups import require
from lineage import away
from pair import read
import numpy as np


def stats(rows):
    v = [x for x in rows if x is not None]
    if not v:
        return dict(n=0, minimum=None, maximum=None, median=None, positive=0)
    return dict(n=len(v), minimum=min(v), median=median(v), maximum=max(v),
                positive=sum(x > 0 for x in v))


def delta(n, r):
    ratio = {}
    for key in ("gas", "dark", "specific_heat_energy"):
        ratio[key] = n[key]/r[key] if r[key] and n[key] is not None else None
    diff = None if None in (n["fraction"], r["fraction"]) else n["fraction"]-r["fraction"]
    return dict(difference=diff, **ratio)


def paired(side, summary):
    data = [read(f"radial-{code}-{side}.json") for code in ("native", "ref")]
    radii = [50, 100, 200, 400, 800]
    for code, sample in zip(("native", "ref"), data, strict=True):
        require(sample["radii"] == radii and sample["side"] == side and sample["code"] == code
                and sample["a"] == summary["a"][f"{code}-{side}"], "wrong endpoint")
    pairs = summary["groups"]["64"]["nominal"]
    high, = summary["groups"]["100"]["nominal"]
    identities = []
    for n, r, p in zip(data[0]["groups"], data[1]["groups"], pairs, strict=True):
        require(all(n[k] == r[k] for k in ("native", "ref", "shared", "id_sha256")) and
                all(n[k] == p[str(side)][k]["leader"] for k in ("native", "ref")), "group")
        x, y = [np.array(row["centres"]["common"]) for row in (n, r)]
        shifts = [float(np.linalg.norm(away(np.array(row["centres"]["full"])-point)))
                  for point, row in zip((x, y), (n, r), strict=True)]
        identities.append(dict(native=n["native"], ref=r["ref"], shared=n["shared"],
                               centre_gap_mpc_h=float(np.linalg.norm(away(x-y))),
                               full_group_shift_mpc_h=shifts))
    special, = [i for i, p in enumerate(pairs) if p == high]
    profiles = {}
    for case in ("common-centre", "common-site", "full-centre", "full-site"):
        profiles[case] = []
        for j, radius in enumerate(radii):
            rows = [delta(n["profiles"][case][j], r["profiles"][case][j])
                    for n, r in zip(data[0]["groups"], data[1]["groups"], strict=True)]
            totals = {k: stats([r[k] for r in rows]) for k in rows[0]}
            profiles[case].append(dict(kpc_h=radius, **totals, pairs=rows, high=rows[special]))
    return dict(identities=identities, high_index=special, profiles=profiles)


def plot(report):
    """The horizontal offsets of the eight dots identify pairs, not different radii."""
    columns = [report[s]["profiles"]["common-centre"] for s in (32, 64)]
    values = [p["difference"] for col in columns for row in col for p in row["pairs"]
              if p["difference"] is not None]
    step = max(.1, ceil((max(values+[0])-min(values+[0]))*2)/10)
    bottom = floor(min(values+[0])/step-.1)
    top = ceil(max(values+[0])/step+.1)
    def y(v):
        return 420-286*(v/step-bottom)/(top-bottom)

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="524" viewBox="0 0 1040 524">',
           '<title>Gas fraction differences for eight matched dark haloes</title>',
           '<rect width="1040" height="524" fill="#fafbfc"/>',
           '<g font-family="DejaVu Sans, sans-serif" fill="#192d3c">']

    def label(x, h, text, size=14, anchor="middle", weight=400):
        svg.append(f'<text x="{x}" y="{h}" font-size="{size}" text-anchor="{anchor}" '
                   f'font-weight="{weight}">{text}</text>')
    def line(x1, y1, x2, y2, color, width=1):
        svg.append(f'<path d="M{x1} {y1:.2f} L{x2} {y2:.2f}" stroke="{color}" stroke-width="{width}"/>')
    def dot(x1, y1, color, radius):
        svg.append(f'<circle cx="{x1}" cy="{y1:.2f}" r="{radius}" fill="{color}" '
                   'stroke="#fafbfc" stroke-width="1"/>')

    label(35, 38, "Enclosed gas fraction at matched physical radii", 24, "start", 700)
    label(35, 68, "OpenMHD minus AREPO, in units of the cosmic baryon fraction", 15, "start")
    line(627, 62, 658, 62, "#006c68", 3)
    label(666, 67, "median", 14, "start")
    dot(756, 62, "#577092", 5)
    label(766, 67, "pair", 14, "start")
    dot(836, 62, "#c24913", 6)
    label(846, 67, "higher-cut pair", 14, "start")
    for x0, side, col in zip((78, 570), (32, 64), columns, strict=True):
        label(x0+202, 111, f"{side}³ gas cells and {side}³ dark particles", 17, weight=600)
        for k in range(bottom, top+1):
            h = y(k*step)
            line(x0, h, x0+408, h, "#85949c" if k == 0 else "#d7dfe3", 1.5 if k == 0 else 1)
            label(x0-10, h+5, f"{k*step:.1f}", 13, "end")
        previous = None
        for j, row in enumerate(col):
            x1 = x0+36+84*j
            label(x1, 446, str(row["kpc_h"]))
            mid = row["difference"]["median"]
            if mid is not None and previous:
                line(*previous, x1, y(mid), "#006c68", 2.5)
            previous = (x1, y(mid)) if mid is not None else None
            if previous:
                line(x1-11, y(mid), x1+11, y(mid), "#006c68", 4)
            for i, p in enumerate(row["pairs"]):
                if p["difference"] is not None:
                    high = i == report[side]["high_index"]
                    dot(x1+7*i-24.5, y(p["difference"]), "#c24913" if high else "#577092",
                        5.5 if high else 4)
    label(520, 476, "Physical radius (kpc/h)", 16, weight=600)
    label(520, 505, "Centres follow shared dark IDs. Dots are offset horizontally to separate groups.", 13)
    svg.extend(["</g>", "</svg>"])
    return ("\n".join(svg)+"\n").encode()


if __name__ == "__main__":
    summary = read("gas-summary.json")
    report = {s: paired(s, summary) for s in (32, 64)}
    chart = plot(report)
    Path("profiles.svg").write_bytes(chart)
    report["figure_sha256"] = sha256(chart).hexdigest()
    raw = (json.dumps(report, indent=2, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", sha256(raw).hexdigest())
