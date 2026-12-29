"""Where the moved mesh loses the field: python3 moved_cells.py FOLDER   (cells-0.bin ... cells-8.bin)

Reads the tables of `moved.sh where`. Needs NumPy. A bad cell differs from the
exact field by more than 0.02 μG, a fifth of the largest exact value.
"""
import sys
from pathlib import Path
import numpy as np

NAMES = "id x y z volume density pressure vx vy vz metals offset low high faces support reach failed a ex ey ez bx by bz".split()
folder = Path(sys.argv[1])


def load(step):
    raw = np.fromfile(folder / f"cells-{step}.bin", "<f4").reshape(-1, len(NAMES)).astype(float)
    t = dict(zip(NAMES, raw.T))
    t["r"] = np.hypot(t["x"], t["y"])
    t["error"] = np.sqrt(sum((t["b" + k] - t["e" + k]) ** 2 for k in "xyz"))
    t["field"] = np.sqrt(sum(t["b" + k] ** 2 for k in "xyz"))
    t["exact"] = np.sqrt(sum(t["e" + k] ** 2 for k in "xyz"))
    t["loss"] = t["volume"] * t["error"]
    t["h"] = np.cbrt(t["volume"])
    return t


def shares(t, bad, key, edges):
    for a, b in zip(edges[:-1], edges[1:]):
        inside = (t[key] >= a) & (t[key] < b)
        if inside.any():
            print(f"  {key} {a:g}..{b:g}: cells {inside.sum()} bad {(bad & inside).sum()} "
                  f"({100 * (bad & inside).sum() / inside.sum():.2f}%) share of error {100 * t['loss'][inside].sum() / t['loss'].sum():.1f}%")


first = load(0)
start = dict(zip(first["id"].astype(int), range(len(first["id"]))))
for step in range(9):
    if not (folder / f"cells-{step}.bin").exists():
        continue
    t = load(step)
    bad = t["error"] > 0.02
    total = (t["volume"] * t["exact"]).sum()
    print(f"STEP {step} cells {len(bad)} bad {bad.sum()} failed {int(t['failed'].sum())} error {t['loss'].sum() / total:.4f} "
          f"of it in bad cells {100 * t['loss'][bad].sum() / t['loss'].sum():.1f}% volume of bad {100 * t['volume'][bad].sum() / t['volume'][t['exact'] > 0].sum():.3f}%")
    if not bad.any():
        continue
    shares(t, bad, "r", [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 9.5])
    t["height"] = np.abs(t["z"])
    shares(t, bad, "height", [0, .01, .02, .04, .06, .08, .1, .125, .25])
    good = ~bad & (t["exact"] > 0)
    for key in ("h", "offset", "low", "high", "faces", "support", "reach", "density", "pressure"):
        q = lambda m: "/".join(f"{v:.3g}" for v in np.percentile(t[key][m], [5, 50, 95]))
        print(f"  {key}: bad {q(bad)} good {q(good)}")
    where = np.array([start.get(int(i), -1) for i in t["id"]])
    known = where >= 0
    dz = np.where(known, t["z"] - first["z"][where], np.nan)
    dr = np.where(known, np.hypot(t["x"] - first["x"][where], t["y"] - first["y"][where]), np.nan)
    print(f"  moved |dz| pc median bad {1e3 * np.nanmedian(np.abs(dz[bad])):.2f} good {1e3 * np.nanmedian(np.abs(dz[good])):.2f}; "
          f"in the plane bad {1e3 * np.nanmedian(dr[bad]):.1f} good {1e3 * np.nanmedian(dr[good]):.1f}")
    for i in np.argsort(-t["field"])[:6]:
        print("  top", int(t["id"][i]), *(f"{k} {t[k][i]:.4g}" for k in ("r", "z", "h", "field", "exact", "offset", "low", "high", "faces", "support", "reach", "density", "pressure", "vz")))
