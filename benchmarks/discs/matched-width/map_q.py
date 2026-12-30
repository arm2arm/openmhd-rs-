"""Cross-check the Q failure from the 17 contemporaneous density/pressure maps."""

import gzip
import hashlib
import json
import math
from pathlib import Path
import struct
import sys

from sheet import read


def measure(raw, cells):
    if len(raw) != 8*cells:
        raise ValueError("wrong map size")
    values = struct.unpack(f"<{2*cells}f", raw)
    if not all(v > 0 and math.isfinite(v) for v in values):
        raise ValueError("invalid cell")
    density, pressure = values[:cells], values[cells:]
    mass = math.fsum(density)
    sounds = math.fsum(math.sqrt((5/3)*p/r) for p, r in zip(pressure, density))
    return dict(column=mass/cells, pressure=math.fsum(pressure)/cells, q=sounds/(0.2*math.pi*mass))


def mean(samples):
    return math.fsum(a["q"]+b["q"] for a, b in zip(samples, samples[1:]))/(2*(len(samples)-1))


def reduce(folder, history):
    raw = history.read_bytes()
    if history.suffix == ".gz":
        raw = gzip.decompress(raw)
    rows = read(raw, False)
    if rows[-1]["t"] != 600:
        raise ValueError("incomplete")
    maps = []
    for t in range(200, 601, 25):
        raw_map = (folder/f"map-{t:04d}.bin").read_bytes()
        m = measure(raw_map, 256**2)
        errors = dict(column=m["column"]-1, **{k: m[k]/rows[4*t][k]-1 for k in ("pressure", "q")})
        maps.append(dict(time=t, sha256=hashlib.sha256(raw_map).hexdigest(), **m, errors=errors,
                         passed=max(map(abs, errors.values())) <= 1e-6))
    windows = []
    for a, b in [(200, 600)]+[(s, s+100) for s in range(200, 600, 100)]:
        windows.append(dict(first=a, last=b, maps=mean([m for m in maps if a <= m["time"] <= b]),
                            dense=mean(rows[4*a:4*b+1])))
    return dict(history=hashlib.sha256(raw).hexdigest(), passed=all(m["passed"] for m in maps),
                windows=windows, maps=maps)


if __name__ == "__main__":
    print(json.dumps(reduce(*map(Path, sys.argv[1:])), indent=2, allow_nan=False))
