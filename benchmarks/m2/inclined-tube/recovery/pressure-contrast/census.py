"""Reconstruct selected opening faces from archived states after evolution."""
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys


def require(ok, message):
    if not ok:
        raise ValueError(message)


def neighbors(n, index):
    z, rem = divmod(index, n*n)
    y, x = divmod(rem, n)
    for k, stride, size in ((x, 1, n), (y, n, n), (z, n*n, 2*n)):
        yield index+stride*((k+1) % size-k), index+stride*((k-1) % size-k)


def flags(n, vectors):
    require(len(vectors) == 2*n**3, "missing cell")
    energy = [x*x+y*y+z*z for x, y, z in vectors]
    require(all(math.isfinite(p) for p in energy), "unrepresentable pressure")
    marked = bytearray(len(vectors))
    for i, p in enumerate(energy):
        stencil = [p]+[energy[j] for pair in neighbors(n, i) for j in pair]
        marked[i] = 2*min(stencil) < max(stencil) <= 2*p
    return marked


def overlap(n, marked, tick):
    """Classify already selected faces against the archived geometric mask."""
    chosen = geometric = both = 0
    for i, active in enumerate(marked):
        z, rem = divmod(i, n*n)
        y, x = divmod(rem, n)
        for k, (j, _) in enumerate(neighbors(n, i)):
            applied = active or marked[j]
            u = (x+.5+.5*(k == 0)+.5*(z+.5+.5*(k == 2)))/n-2*tick/1024
            v = (y+.5+.5*(k == 1))/n-tick/1024
            radius = math.hypot((u-round(u))*2/math.sqrt(5), v-round(v))
            band = .3-1/16 <= radius < .3+1/16
            chosen += applied
            geometric += band
            both += applied and band
    return dict(selected=chosen, geometric=geometric, both=both)


def openings(n, raw):
    header = f"PAIRED_TUBE_1 {n}\n".encode()
    m = n//16
    width = 8+208*2*n**3
    require(n in (16, 32) and raw.startswith(header)
            and len(raw) == len(header)+width*(2+2*m), "archive layout")
    result = []
    for i, step in enumerate(range(11*m, 13*m), 1):
        offset = len(header)+width*i
        row = raw[offset:offset+width]
        require(row[:8] == struct.pack("<Q", step), "opening clock")
        vectors = list(struct.iter_unpack("<80x3d104x", row[8:]))
        marked = flags(n, vectors)
        result.append(dict(step=step, frame=sha256(row).hexdigest(),
                           marked=sum(marked), digest=sha256(marked).hexdigest(),
                           **overlap(n, marked, step//m)))
    return result


if __name__ == "__main__":
    print("CENSUS", json.dumps(openings(int(sys.argv[1]), Path("coupled.bin").read_bytes()),
                               sort_keys=True, allow_nan=False))
