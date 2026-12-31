"""Signed contributions to the D/W difference in the original 60-bin second moment."""

import gzip
import json
from math import fsum
from pathlib import Path


def split(rows, species, cut, scale2=1):
    m = [fsum(row["layers"][j][species] for row in rows) for j in range(60)]
    z = [abs(2*j - 59)/20 for j in range(60)]
    total = fsum(m)
    moment = [w/total*x*x/scale2 for w, x in zip(m, z)]
    inside = fsum(v for v, x in zip(moment, z) if x < cut)
    outside = fsum(v for v, x in zip(moment, z) if x >= cut)
    if abs(inside+outside-fsum(moment)) > 1e-12:
        raise ValueError("moment mismatch")
    mass = fsum(w for w, x in zip(m, z) if x >= cut)/total
    return dict(mass_out=mass, outside=outside, inside=inside, whole=fsum(moment))


def contributions(data):
    out = {}
    for quantity in ("gas", "dust", "ratio"):
        out[quantity] = []
        for cut in (0.3, 0.5, 1, 1.5, 2):
            pair = {}
            for n in ("D", "W"):
                scale2 = split(data[n], 0, cut)["whole"] if quantity == "ratio" else 1
                pair[n] = split(data[n], int(quantity != "gas"), cut, scale2)
            d, w = pair["D"], pair["W"]
            share = (w["outside"]-d["outside"])/(w["whole"]-d["whole"])
            out[quantity].append(dict(cut=cut, **pair, share=share))
    return out


if __name__ == "__main__":
    path = Path(__file__).with_name("pictures.json.gz")
    print(json.dumps(contributions(json.loads(gzip.decompress(path.read_bytes()))), indent=2, allow_nan=False))
