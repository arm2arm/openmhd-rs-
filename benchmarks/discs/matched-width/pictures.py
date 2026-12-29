"""Condense the 52 registered archived pictures and two sealed checkpoints."""

import gzip
import hashlib
import json
from pathlib import Path
import struct
import sys

import numpy as np

from capture import CHECKPOINTS

PICTURES = {20: "30befad574ad006e9dd5fa281af78b97f84a0c7ead087d93fc9dfd856d042ae3",
            40: "1ea7818de0b44ef6a0535a95bd18da9e9c32bb20ef2cccefb44b05f3bf3fd0c5"}


def grains(raw, width, q):
    """Match discbx01 order and masses to the single precision picture."""
    header = np.frombuffer(raw, "<f8", 31)
    if (hashlib.sha256(raw).hexdigest() != CHECKPOINTS[width]
            or hashlib.sha256(raw[:-32]).digest() != raw[-32:]
            or struct.unpack_from("<8sQ", raw) != (b"discbx01", 18)
            or struct.unpack_from("<Q", raw, 33*8)[0] != len(q)
            or tuple(header[[20, 26, 27, 28, 29]]) != (100, width, width, 6, 1.5)):
        raise ValueError("unrecognized checkpoint")
    c = np.frombuffer(raw[34*8:-32], "<f8").reshape(len(q), 16)
    if (not np.isfinite(c).all() or np.any(c[:, 12] <= 0)
            or not np.array_equal(c[:, 3].astype("<f4"), q[:, 3])
            or not np.allclose(q[:, 9]*q[:, 3]/q[:, 4], c[:, 12], rtol=2e-7, atol=1e-25)):
        raise ValueError("unmatched fluids")
    return c[:, 3], c[:, 12], c[:, 15]/c[:, 12]


def deposit(z, volume, weights, n):
    """Clip column ends at walls and partition by bin overlap."""
    half = np.cbrt(volume)/2
    lo, hi = np.maximum(0, z-half), np.minimum(6, z+half)
    first = np.minimum((lo*n/6).astype(int), n-1)
    last = np.minimum((hi*n/6).astype(int), n-1)
    out = np.zeros((n, len(weights)))
    for offset in range(int((last-first).max())+1):
        keep = (last-first >= offset)
        j = first[keep]+offset
        overlap = np.minimum(hi[keep], (j+1)*6/n) - np.maximum(lo[keep], j*6/n)
        fraction = np.maximum(0, overlap)/(hi[keep]-lo[keep])
        for k, w in enumerate(weights):
            out[:, k] += np.bincount(j, w[keep]*fraction, minlength=n)
    if not np.allclose(out.sum(axis=0), [w.sum() for w in weights], rtol=1e-11, atol=1e-10):
        raise ValueError("column projection lost weight")
    return out.tolist()


def tile(x, y, z, m, side, width):
    """Split the unbinned second moment by horizontal tile, without fitting."""
    n = width//side
    j = ((x % width)//side).astype(int) + n*((y % width)//side).astype(int)
    mass = np.bincount(j, m)
    centre = np.bincount(j, z*m)/np.where(mass > 0, mass, 1)
    return [float((m*(z-centre[j])**2).sum()), float((mass*centre**2).sum())]


def compress(folder, label, width, index):
    raw = (folder/label/f"snap-{index:04d}.bin").read_bytes()
    count, t = struct.unpack_from("<Qd", raw)
    q = np.frombuffer(raw, "<f4", offset=16).reshape(count, 10).astype(float)
    if (t != 2*index or not np.isfinite(q).all() or np.any(q[:, [3, 4, 5, 9]] <= 0)
            or np.any(q[:, 2] < 0) or np.any(q[:, 2] > 6)):
        raise ValueError("invalid picture")
    x, y, z, gas, rho, p, _, _, w, grains_rho = q.T
    volume = gas/rho
    dust = volume*grains_rho
    if abs(volume.sum()/(6*width**2)-1) > 1e-6:
        raise ValueError("invalid volume")
    digest = hashlib.sha256(raw).hexdigest()
    d = dict(time=t, count=count, sha256=digest, cell=float(np.average(np.cbrt(volume), weights=dust)),
             sound=float(np.average(np.sqrt(p/rho), weights=gas)), w2=float(np.average(w*w, weights=gas)),
             layers=deposit(z, volume, [gas, dust], 60), bins=deposit(z, volume, [volume, gas, dust], 61))
    for name, m in (("gas", gas), ("dust", dust)):
        d[name] = dict(mass=float(m.sum()), second=float((m*(z-3)**2).sum()),
                       tiles={str(s): tile(x, y, z-3, m, s, width) for s in (1, 2, 5)})
    if t == 100:
        if digest != PICTURES[width]:
            raise ValueError("wrong endpoint")
        gas64, dust64, velocity = grains((folder/f"{label}.restart").read_bytes(), width, q)
        d["restart"] = CHECKPOINTS[width]
        d["flux"] = deposit(z, volume, [volume, gas64, dust64, volume*velocity, dust64*velocity], 61)
    return d


if __name__ == "__main__":
    data = {n: [compress(Path(sys.argv[1]), n, width, i) for i in range(25, 51)]
            for n, width in (("D", 20), ("W", 40))}
    encoded = json.dumps(data, sort_keys=True, allow_nan=False).encode("ascii")
    Path(sys.argv[2]).write_bytes(gzip.compress(encoded, mtime=0))
