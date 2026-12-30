"""Supplementary cellwise comparison to archived fixed-grid runs."""
import argparse
import gzip
import json
import lzma
import math
from pathlib import Path
import struct

from reduce import CASES, HERE, SCALE, old, require, schedule, sha


def compare(raw, history, key):
    n, times = schedule(key)
    if key == "full-16":
        path = history/"crossing/fixed.txt.gz"
        digest = json.loads((HERE.parent/"crossing/summary.json").read_bytes())["cases"]["fixed"]["sha256"]
    else:
        path = history/f"rectangular/rows/fixed-{n}.txt.gz"
        digest = json.loads(old("rectangular/through-32.json"))["cases"][f"fixed-{n}"]["archived_sha256"]
    require(sha(path.read_bytes()) == digest, "original stream")
    checks = []
    with gzip.open(path, "rb") as source, lzma.open(raw/key/"pairs.bin.xz", "rb") as pair:
        require(pair.readline() == f"PAIRED_TUBE_1 {n}\n".encode(), "header")
        for step in times:
            for line in source:
                if line.startswith(f"FRAME {step} ".encode()):
                    break
            else:
                raise ValueError(f"missing original step {step}")
            require(pair.read(8) == struct.pack("<Q", step), "pair step")
            maxima = [0.]*5
            changed = 0
            for i in range(2*n**3):
                c = source.readline().split()
                require(len(c) == 21 and c[0] == b"C" and int(c[1]) == i, "original cell")
                a = struct.unpack("<26d", pair.read(26*8))
                v = float(c[5])
                require(v == 1/n**3, "cell volume")
                # The earlier output did not include the cleaning scalar.
                e = (max(abs(x-float(y)) for x, y in zip(a[:5], c[6:11]))/v,
                     abs(a[5]-float(c[20])), math.dist(a[6:9], map(float, c[11:14]))/SCALE,
                     math.dist(a[10:13], map(float, c[14:17]))/SCALE,
                     max(abs(x-float(y)) for x, y in zip(a[13:16], c[17:20])))
                require(all(map(math.isfinite, e)), "invalid difference")
                changed += any(e)
                maxima = list(map(max, maxima, e))
            checks.append(dict(step=step, differing_cells=changed, conservative_density=maxima[0],
                               pressure=maxima[1], potential_over_scale=maxima[2],
                               field_over_scale=maxima[3], divergence=maxima[4]))
        require(not pair.read(1), "trailing data")
    return dict(archived_sha256=digest, frames=checks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    parser.add_argument("--history", type=Path, default=HERE.parent)
    args = parser.parse_args()
    table = {k: compare(args.raw, args.history, k) for k in CASES}
    print(json.dumps(table, sort_keys=True, indent=2, allow_nan=False))
