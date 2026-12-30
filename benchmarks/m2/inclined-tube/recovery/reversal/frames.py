"""Independently read the fresh paired vectors and their radial contributions."""
from hashlib import sha256
import json
import math
import struct
import sys

WINDOWS = (10, 11, 12)
BANDS = ("axis", "interior", "rim", "exterior")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def radii(n, window):
    t = window/1024
    regions = [[] for _ in BANDS]
    for i in range(2*n**3):
        z, q = divmod(i, n*n)
        y, x = divmod(q, n)
        u = (x+.5)/n + (z+.5)/(2*n) - 2*t
        v = (y+.5)/n - t
        r = math.hypot((u-round(u))*2/math.sqrt(5), v-round(v))
        index = sum(r >= cutoff for cutoff in (1/16, .3-1/16, .3+1/16))
        regions[index].append(i)
    return regions


def read(raw, n, *, carried=False):
    require(n in (16, 32) and raw.readline(80) == f"PAIRED_TUBE_1 {n}\n".encode(), "pair header")
    m, count = n//16, 2*n**3
    regions = {j: radii(n, j) for j in WINDOWS}
    frames = []
    first, label = (11, "carried") if carried else (10, "local")
    for step in (0, *range(first*m, 13*m+1)):
        clock = raw.read(8)
        row = raw.read(208*count)
        require(clock == struct.pack("<Q", step) and len(row) == 208*count, "pair length or clock")
        cells = list(struct.iter_unpack("<26d", row))
        require(all(all(map(math.isfinite, c)) and c[0] > 0 and c[5] > 0 for c in cells),
                "gas or nonfinite row")
        totals = [math.fsum(c[k] for c in cells) for k in range(5)]
        if not step:
            require(all(c[6:16] == c[16:] for c in cells), "different seeds")
            gas = totals
            scales = [gas[0]] + [math.sqrt(2*gas[0]*gas[4])]*3 + [gas[4]]
            b2 = math.fsum(math.hypot(*c[10:13])**2 for c in cells)/count
        budget = max(abs(x-y)/s for x, y, s in zip(totals, gas, scales))
        require(budget <= 1e-10, "conservation")
        fields = {}
        for name, pos in (("drift", 10), (label, 20)):
            values = [c[pos:pos+3] for c in cells]
            digest = sha256()
            for b in values:
                digest.update(struct.pack("<3d", *b))
            energy = math.fsum(math.hypot(*b)**2 for b in values)/count/b2
            axial = [abs(2*z-x)/math.sqrt(5)/count/math.sqrt(b2) for x, _, z in values]
            mean = math.hypot(*(math.fsum(a)/count for a in zip(*values)))/.001
            require(mean <= 1e-9, "mean field")
            div = [math.sqrt(math.fsum(c[pos+j]**2 for c in cells)/count) for j in (3, 4, 5)]
            groups = {str(j): [math.fsum(axial[i] for i in ids) for ids in bins]
                      for j, bins in regions.items() if j*m <= step <= (j+1)*m}
            fields[name] = dict(digest=digest.hexdigest(), energy=energy, axial=math.fsum(axial),
                                mean_over_scale=mean, divergence_rms=div, groups=groups)
        frames.append(dict(step=step, sha256=sha256(clock+row).hexdigest(),
                           conservation=budget, fields=fields))
    require(not raw.read(1), "trailing frames")
    return dict(n=n, initial_b2=b2, counts={str(j): list(map(len, v)) for j, v in regions.items()},
                frames=frames)


if __name__ == "__main__":
    with open("frames.bin", "rb") as stream:
        print("CHECK", json.dumps(read(stream, int(sys.argv[1])), allow_nan=False, sort_keys=True))
