"""Separate interpolation, front mass and fixed-mass errors on the archived controls."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

from cold import HERE, WANTED, p, require


def parts(raw, n, ref):
    _, x, v, heat, dark, dv, h = raw.T
    mid = x+h/2
    speed = (v+np.roll(v, -1))/2
    terms = []
    for sign in (-1, 1):
        ids = np.where(sign*mid > 0)[0][::sign]
        mass = np.full(n//2, p.PART/n)
        found = p.half(sign*mid[ids], mass, h[ids], -sign*speed[ids]*mass,
                       heat[ids], np.zeros_like(mass))
        edges = np.append(sign*mid[ids]-h[ids]/2, sign*mid[ids[-1]]+h[ids[-1]]/2)
        here, there = np.interp([found["front_mass"], ref["front_mass"]],
                                np.linspace(0, 1, n//2+1), edges)
        terms.append([found["front_place"]-here, here-there, there-ref["front_place"]])
    pieces = np.mean(terms, axis=0)/ref["front_place"]
    return dict(zip(("centres", "mass", "fixed"), pieces))


def measure(folder):
    results = {}
    for report in ("cold.json", "curvature.json"):
        data = json.loads((HERE/report).read_bytes())
        for law, study in data.items():
            if law == "reference_sha256":
                continue
            for key, case in study["cases"].items():
                name = f"{law}-{key}"
                n = int(key.split("-")[0])
                raw = (folder/(name+".txt")).read_bytes()
                require(sha256(raw).hexdigest() == case["sha256"], "changed layers")
                lines = iter(raw.decode().splitlines()[1:])
                rows = {}
                for epoch in p.EPOCHS:
                    require(float(next(lines).split()[1]) == epoch, "epoch")
                    layers = np.array([next(lines).split()[1:] for _ in range(n)], dtype=float)
                    if epoch not in p.AFTER:
                        continue
                    a = f"{epoch:.2f}"
                    row = parts(layers, n, WANTED[a])
                    stored = case["profiles"][a]
                    signed = np.copysign(stored["errors"]["front_place"],
                                         stored["front_place"]-WANTED[a]["front_place"])
                    require(abs(sum(row.values())-signed) <= 1e-10, "reconstruction")
                    rows[a] = dict(**row, signed=signed)
                results[name] = rows
    return results


if __name__ == "__main__":
    print(json.dumps(measure(Path(sys.argv[1])), indent=1, allow_nan=False))
