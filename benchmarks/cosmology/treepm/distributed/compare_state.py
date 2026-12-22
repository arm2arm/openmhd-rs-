"""Compare a binary TreePM state with a synchronized CSV snapshot.

Usage: compare_state.py STATE.bin SNAPSHOT.csv BOX_LENGTH
Differences are matched by particle ID and given in units of the box length
and of the RMS canonical momentum.
"""
import json
import sys

import numpy as np

state, snapshot, length = sys.argv[1], sys.argv[2], float(sys.argv[3])
row = np.dtype([("id", "<u8", 2), ("mass", "<f8"), ("x", "<f8", 3), ("q", "<f8", 3)])
a = np.fromfile(state, row, offset=128)
a = a[np.argsort(a["id"][:, 1])]
with open(snapshot) as f:
    names = f.readline().strip().split(",")
    b = np.loadtxt(f, delimiter=",")
column = {name: i for i, name in enumerate(names)}
b = b[np.argsort(b[:, column["id"]])]
if len(a) != len(b) or np.any(a["id"][:, 1] != b[:, column["id"]].astype(np.uint64)):
    raise SystemExit("particle IDs differ")
if np.any(a["mass"] != b[:, column["mass"]]):
    raise SystemExit("particle masses differ")
dx = a["x"] - b[:, [column[k] for k in ("x", "y", "z")]]
dx -= length * np.round(dx / length)
q = b[:, [column[k] for k in ("qx", "qy", "qz")]]
dq = np.linalg.norm(a["q"] - q, axis=1)
dx = np.linalg.norm(dx, axis=1) / length
scale = np.sqrt(np.mean(np.sum(q * q, axis=1)))
print(json.dumps({
    "particles": len(a),
    "position_rms": float(np.sqrt(np.mean(dx * dx))),
    "position_p99": float(np.quantile(dx, 0.99)),
    "position_max": float(dx.max()),
    "momentum_rms": float(np.sqrt(np.mean(dq * dq)) / scale),
    "momentum_p99": float(np.quantile(dq, 0.99) / scale),
    "momentum_max": float(dq.max() / scale),
}))
