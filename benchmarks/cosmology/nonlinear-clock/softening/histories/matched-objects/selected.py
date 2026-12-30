"""Publish the seven selected objects from the retained data without a plotting dependency."""
import argparse
import csv
import gzip
import json
from pathlib import Path
import sys


def rows(data):
    for anchor in sorted(data["local_anchors"]["eps020-local"], key=int):
        obj = data["groups"][anchor]
        for case, r in obj["measurements"].items():
            other = data["local_anchors"][case][anchor]
            second = other.get("secondary", {})
            yield dict(coarse_id=anchor, case=case, best_id=r["leader"], size=r["size"],
                       shared=r["shared"], reciprocal=int(r["reciprocal"]),
                       local_best_id=other["leader"], local_shared=other["shared"],
                       secondary_best_id=second.get("leader"), secondary_shared=second.get("shared"),
                       half_radius=r["inner"], radius=r["radius"], coarse_centre=r["fixed"],
                       mass_at_radius=r["mass"])


def chart(data):
    groups = sorted(data["local_anchors"]["eps020-local"], key=int)
    navy, blue, red, grey = "#172f49", "#245ca6", "#b54323", "#526980"

    def label(x, y, body, size=16, color=navy, align="start", weight=400):
        print(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" '
              f'font-weight="{weight}" fill="{color}">{body}</text>')

    print('<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="542" '
          'viewBox="0 0 1000 542" font-family="Arial, Helvetica, sans-serif">')
    print('<title>Net particle changes in seven groups under local step refinement</title>')
    print('<desc>The two largest FoF gains are 72 and 98 particles. The corresponding '
          'enclosed counts change by 0 and 1.</desc>')
    print('<rect width="1000" height="542" fill="#fff"/>')
    label(30, 40, "Two joins add 170 FoF members and one enclosed particle", 27, weight=700)
    label(30, 72, "Local minus coarse at a = 1, ε = 0.02 comoving Mpc/h. Each bar gives a net change in particle count.", 18, grey)
    for x, color, name in [(30, blue, "Friends-of-friends membership"), (377, red, "Within 1.0524 comoving Mpc/h")]:
        print(f'<rect x="{x}" y="98" width="21" height="11" fill="{color}"/>')
        label(x+31, 110, name, 17, color, weight=700)
    print('<rect x="22" y="156" width="956" height="96" fill="#f3f6fa"/>')
    label(112, 145, "Coarse ID", 15, grey, "end")
    label(214, 145, "FoF size", 15, grey, "middle")
    for n in range(0, 101, 20):
        x = 319 + n*6
        print(f'<path d="M{x} 156V492" stroke="#d7e1eb"/>')
        label(x, 145, n, 15, grey, "middle")
    for i, key in enumerate(groups):
        y = 180+48*i
        row = data["groups"][key]["measurements"]
        a, b = row["eps020-coarse"], row["eps020-local"]
        label(112, y+6, key, 18, navy, "end", weight=700)
        label(214, y+6, f'{a["size"]} → {b["size"]}', 18, navy, "middle")
        for field, dy, color in [("size", -7, blue), ("radius", 7, red)]:
            n = b[field]-a[field]
            if not 0 <= n <= 100:
                raise ValueError("outside chart scale")
            print(f'<rect x="319" y="{y+dy-5}" width="{n*6}" height="10" fill="{color}"/>')
            label(327+n*6, y+dy+5, f"+{n}" if n else "0", 15, color, weight=700)
    label(30, 523, "Spheres follow the median position of the same coarse particle IDs. The shaded rows show the two joins.", 16, grey)
    print('</svg>')


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--chart", action="store_true")
    args = cli.parse_args()
    data = json.loads(gzip.decompress(Path(__file__).with_name("objects.json.gz").read_bytes()))
    if args.chart:
        chart(data)
    else:
        entries = list(rows(data))
        writer = csv.DictWriter(sys.stdout, list(entries[0]), delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(entries)
