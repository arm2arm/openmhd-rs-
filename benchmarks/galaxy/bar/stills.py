#!/usr/bin/env python3
"""Maps for the still pictures of the paper, reduced from the snapshots and orbit files.

    stills.py time OUT.npz NONE_RUN HOLE_RUN      stars and gas of one pair at 0.5, 1, 2 and 3 Gyr
    stills.py orbits OUT.npz ORBITS TABLES        disc stars by orbit class, three pairs, 2.1 to 3.0 Gyr

ORBITS holds none-1-210.npz and so on, TABLES none-1.tsv and so on, both written by orbits.py. Every map shows the plane of the
disc with the bar along x and rotation counterclockwise, in suns per square parsec or in stars per square kpc. Each particle is
spread over a Gaussian as wide as the distance to its 16th neighbour, so that sparse regions look smooth. This changes the look and not the mass.
"""
import sys

import numpy as np
from scipy.ndimage import gaussian_filter
from scipy.spatial import cKDTree

DARK, DISK, BULGE, YOUNG, HOLE = range(5)
HALF, PIXELS, EDGE = 10.0, 400, 60  # half width in kpc, pixels a side, extra pixels around the map while smoothing
TIMES = (50, 100, 200, 300)
KINDS = {"x1": 1, "box": 4, "disc inside": 8, "disc outside": 9}


def turn(x, angle):
    c, s = np.cos(angle), np.sin(angle)
    return np.c_[c * x[:, 0] - s * x[:, 1], s * x[:, 0] + c * x[:, 1], x[:, 2:]]


def smooth(x, w, neighbours=16, finest=0.06, coarsest=1.0):
    """Mass per square kpc on the map. Particles are sorted into steps of 2^(1/3) in width."""
    side = 2 * HALF / PIXELS
    near = (np.abs(x[:, :2]) < HALF + EDGE * side).all(1)
    x, w = x[near], w[near]
    width = np.clip(cKDTree(x).query(x, neighbours + 1, workers=4)[0][:, -1], finest, coarsest)
    step = np.round(3 * np.log2(width / finest)).astype(int)
    reach = HALF + EDGE * side
    out = np.zeros((PIXELS + 2 * EDGE,) * 2)
    for k in np.unique(step):
        own = step == k
        h = np.histogram2d(x[own, 1], x[own, 0], out.shape[0], [[-reach, reach]] * 2, weights=w[own])[0]
        out += gaussian_filter(h, finest * 2 ** (k / 3) / side, mode="constant")
    return out[EDGE:-EDGE, EDGE:-EDGE] / side**2


def snapshot(name):
    """Time, gas positions and masses, body positions, masses and kinds, about the bulge as in orbits.picture."""
    raw = open(name, "rb").read()
    cells, count = map(int, np.frombuffer(raw, "<u8", 2))
    gas = np.frombuffer(raw, "<f4", cells * 7, 24).reshape(-1, 7).astype(float)
    body = np.frombuffer(raw, "<f4", count * 6, 24 + 28 * cells).reshape(-1, 6).astype(float)
    kind = body[:, 4].astype(int)
    x = body[kind == BULGE, :3]
    c = np.median(x, 0)
    for r in (3, 1.5, 0.7, 0.7):
        c = x[((x - c) ** 2).sum(1) < r * r].mean(0)
    return np.frombuffer(raw, "<f8", 1, 16)[0], gas[:, :3] - c, gas[:, 3], body[:, :3] - c, body[:, 3], kind


def angle(x, m):
    """Direction of the m = 2 wave of the inner 3 kpc."""
    near = np.hypot(x[:, 0], x[:, 1]) < 3
    return 0.5 * np.angle((m * np.exp(2j * np.arctan2(x[:, 1], x[:, 0])))[near].sum())


def pair(out, runs):
    maps, times, holes = np.zeros((2, 2, len(TIMES), PIXELS, PIXELS), "f4"), np.zeros((2, len(TIMES))), np.full((2, len(TIMES), 2), np.nan)
    for i, run in enumerate(runs):
        for j, number in enumerate(TIMES):
            times[i, j], gas, mg, x, m, kind = snapshot(f"{run}/snap-{number:04d}.bin")
            disc, stars = np.isin(kind, (DISK, YOUNG)), np.isin(kind, (DISK, BULGE, YOUNG))
            a = -angle(x[disc], m[disc])
            maps[0, i, j] = smooth(turn(x[stars], a), m[stars]) * 1e4
            maps[1, i, j] = smooth(turn(gas, a), mg) * 1e4
            if (kind == HOLE).any():
                holes[i, j] = turn(x[kind == HOLE], a)[0, :2]
            print(run, number, f"{times[i, j]:.3f} Gyr, stars {m[stars].sum():.3f}, gas {mg.sum():.3f} [1e10 suns]", flush=True)
    np.savez_compressed(out, log_maps=np.log10(np.maximum(maps, 1e-3)).astype("f2"), times=times, holes=holes, half=HALF)


def classes(out, orbits, tables):
    names, maps, share, radius = list(KINDS), np.zeros((2, len(KINDS), PIXELS, PIXELS)), np.zeros((2, len(KINDS))), np.zeros(2)
    for i, name in enumerate(("none", "hole")):
        found, total = [[] for _ in names], 0
        for seed in "123":
            rows = np.genfromtxt(f"{tables}/{name}-{seed}.tsv", names=True, skip_header=1, delimiter="\t")
            for number in range(210, 301, 10):
                d = np.load(f"{orbits}/{name}-{seed}-{number}.npz")
                assert abs(float(d["time"]) - rows["gyr"][rows["picture"] == number][0]) < 0.02
                total += len(d["group"])
                radius[i] += float(d["corotation"]) / 30
                for k, key in enumerate(names):
                    found[k].append(d["start"][d["group"] == KINDS[key]])
        for k, x in enumerate(map(np.vstack, found)):
            share[i, k] = 100 * len(x) / total
            # The frozen galaxy is symmetric, so every star stands for its four images in the plane.
            x = np.vstack([x * s for s in ([1, 1, 1], [-1, 1, 1], [1, -1, 1], [-1, -1, 1])])
            maps[i, k] = smooth(x, np.full(len(x), 0.25 * 1e5 / total), 64)  # for 100 000 stars of the sample
            print(name, names[k], f"{share[i, k]:.2f}%", flush=True)
    np.savez_compressed(out, log_maps=np.log10(np.maximum(maps, 1e-3)).astype("f2"), names=names, share=share, corotation=radius, half=HALF)


if __name__ == "__main__":
    if sys.argv[1] == "time":
        pair(sys.argv[2], sys.argv[3:5])
    else:
        classes(*sys.argv[2:5])
