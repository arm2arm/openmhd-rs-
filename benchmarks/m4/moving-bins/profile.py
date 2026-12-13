"""Reduce the verified 8³ automatic-CFL trace to the eight actual x planes."""
import gzip
import hashlib
import json
from pathlib import Path
import sys
import numpy as np


def profile(root):
    record = json.loads((root/"short.json").read_bytes())
    raw = gzip.decompress((root/"bin-cfl-auto-rest-1/state/outputs/trace.gz").read_bytes())
    return from_trace(record, raw)


def from_trace(record, raw):
    case = record["cases"]["cfl-auto-rest-1"]
    if not all(case["checks"].values()) or hashlib.sha256(raw).hexdigest() != case["trace"]:
        raise ValueError("unverified CFL trajectory")
    rows = [line.split() for line in raw.splitlines()]
    ticks = np.array([r[1:] for r in rows if r[0] == b"TICK"], float)
    cells = np.array([r[2:] for r in rows if r[0] == b"CELL"], float)
    sync = ticks[ticks[:, 1] == ticks[:, 2]]
    planes = np.unique(cells[:, 0])
    x, y, z = [np.unique(cells[:, i]) for i in range(3)]
    uniform = (np.arange(8)+0.5)/8
    if (len(planes) != 8 or max(abs(y-uniform)) > 1e-12 or max(abs(z-uniform)) > 1e-12
            or len(set(map(tuple, cells[:, :3]))) != 512):
        raise ValueError("expected a plane-symmetric product mesh")
    edges = np.r_[0.5*(x[-1]-1+x[0]), 0.5*(x[:-1]+x[1:]), 0.5*(x[-1]+x[0]+1)]
    if abs(edges[0]) > 1e-12:
        raise ValueError("the slice shifted across the box boundary")
    density = []
    volume = []
    for i, p in enumerate(planes):
        slab = cells[cells[:, 0] == p]
        if (len(slab) != 64 or np.ptp(slab[:, 4]) > 1e-11
                or np.max(abs(slab[:, 3]*64-np.diff(edges)[i])) > 1e-12
                or np.max(abs(p+slab[:, 15]-0.5*(edges[i]+edges[i+1]))) > 1e-12):
            raise ValueError("slab is inconsistent with 3D geometry")
        density.append(float(np.average(slab[:, 4], weights=slab[:, 3])))
        volume.append(float(slab[:, 3].mean()))
    return dict(source=record["source"], workflow=case["workflow"], trace=case["trace"],
                x=x.tolist(), y=y.tolist(), faces=edges.tolist(), density=density, volume=volume,
                time=sync[:, 0].tolist(), bins=sync[:, 3:7].astype(int).tolist())


if __name__ == "__main__":
    Path(sys.argv[2]).write_text(json.dumps(profile(Path(sys.argv[1])), indent=2, allow_nan=False)+"\n")
