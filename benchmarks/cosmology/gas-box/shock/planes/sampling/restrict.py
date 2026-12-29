"""Read-only comparison in the original Lagrangian mass coordinate."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import profile as p


def check(ok, label):
    if not ok:
        raise ValueError(label)


def project(x, m, v, energy, n):
    """Primal and dual averages. Dual face zero straddles the periodic seam."""
    size = len(m)
    stride, remainder = divmod(size, n)
    check(remainder == 0 and stride % 2 == 0, "uneven dual tiling")
    check(x.shape == (size+1,) and v.shape == m.shape == energy.shape, "shape")
    check(np.all(m == p.PART / size), "nonuniform mass")
    width, heat = np.diff(x), m * (energy - v*v/2)
    check(np.all(width > 0) and np.all(heat > 0), "reference positivity")
    logk = m*np.log10(heat / (m * p.COLD * (m / (p.PART*width))**(p.GAMMA-1)))

    def group(y):
        return y.reshape(n, stride).sum(axis=1)

    def dual(y):
        return group(np.roll(y, stride//2))

    mass = group(m)
    momentum = group(m*v)
    edge = dual(m*v) / dual(m)
    center = (edge + np.roll(edge, -1)) / 2
    kinetic = m*v*v/2
    variance = dual(kinetic) - dual(m)*edge*edge/2
    direct = group(kinetic) - momentum**2/(2*mass)
    check(min(variance.min(), direct.min()) >= -1e-14, "negative subcell variance")
    closure = {
        "width": group(width).sum() - 1,
        "mass": mass.sum() - p.PART,
        "primal": momentum.sum() - (m*v).sum(),
        "dual": (dual(m)*edge).sum() - (m*v).sum(),
        "center": (mass*center).sum() - (m*v).sum(),
        "heat": group(heat).sum() - heat.sum(),
        "energy": group(heat).sum() + (dual(m)*edge**2/2 + variance).sum() - (m*energy).sum(),
        "primal_energy": (group(heat) + momentum**2/(2*mass) + direct).sum() - (m*energy).sum(),
        "edge_width": np.max(abs(group(width)-np.diff(x[::stride]))),
    }
    check(max(map(abs, closure.values())) <= 1e-12, "closure")
    budget = dict(closure=closure, dual_variance=variance.sum(), primal_variance=direct.sum())
    values = (x[::stride], mass, group(heat), group(logk))
    return values, momentum/mass, center, edge, budget


def crossing(speed, centers, position, fraction):
    peak = int(np.argmax(speed))
    target = speed[peak] * fraction
    inside = peak
    while inside and speed[inside] > target:
        inside -= 1
    if speed[inside] > target or inside == peak:
        return None
    t = (target - speed[inside]) / (speed[inside+1] - speed[inside])
    return dict(inner=inside, mass=centers[inside]+t*(centers[inside+1]-centers[inside]),
                place=position[inside]+t*(position[inside+1]-position[inside]))


def side(edges, m, heat, logk, speed, ref, local):
    x = (edges[:-1]+edges[1:])/2
    y = np.linspace(0, 1, len(m)+1)
    centers = (y[:-1]+y[1:])/2
    widths = np.diff(edges)
    row = p.half(x, m, widths, speed*m, heat, logk)
    lo, half, hi = [crossing(speed, centers, x, f) for f in (0.1, 0.5, 0.9)]
    check(half is not None and abs(half["place"]-row["front_place"]) <= 1e-12
          and abs(half["mass"]-row["front_mass"]) <= 1e-12, "front mismatch")
    width = None if not (hi and lo) else {k: hi[k]-lo[k] for k in ("mass", "place")}
    r = ref["front_place"]
    metrics = dict(front_mass=row["front_mass"], place=row["front_place"], jump=row["jump"],
                   peak=speed.max(), signed=row["front_place"]/r-1,
                   mass_offset=row["front_mass"]-ref["front_mass"],
                   fixed=np.interp(ref["front_mass"], y, edges)/r-1)
    out = dict(metrics=metrics, rise=width, bracket=half["inner"])
    if local:
        i = int(ref["front_mass"] * len(m))
        out["near"] = [[j, x[j], widths[j], speed[j], heat[j]/m[j]] for j in range(i-2, i+3)]
    return row, out


def describe(values, v, ref, local=True):
    x, m, heat, logk = values
    h = len(m)//2
    rows = []
    sides = {}
    for key, edges, sl, sign in (("plus", x[:h+1], slice(0, h), -1),
                                 ("minus", 1-x[:h-1:-1], slice(None, h-1, -1), 1)):
        row, out = side(edges, m[sl], heat[sl], logk[sl], sign*v[sl], ref, local)
        rows.append(row)
        sides[key] = out
    mean = {k: (sides["plus"]["metrics"][k]+sides["minus"]["metrics"][k])/2
            for k in sides["plus"]["metrics"]}
    return dict(sides=sides, mean=mean), rows
