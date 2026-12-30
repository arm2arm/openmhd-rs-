"""Bound the effect of a common endpoint time shift using the archived velocities."""
from collections import defaultdict
import json
from math import floor, isfinite, sqrt
from pathlib import Path
import struct
import sys

from links import Cells, LENGTH, LINK, PAIRS, catalogue, joined, majority, require, squared, summary

CAPS = {"eps020-coarse": .0025, "eps020-local": .0025, "eps020-fine": .00125, "eps020-joint": .00125}
HUBBLE = 100.


def norm2(x):
    return sum(d * d for d in x)


def envelope(r, drift):
    """Minimum and maximum squared separation at shifts in [-1,1] times the cap."""
    speed2 = norm2(drift)
    s = -sum(x * v for x, v in zip(r, drift, strict=True)) / speed2 if speed2 else 0.
    s = min(1., max(-1., s))

    def at(t):
        return norm2(x + t * v for x, v in zip(r, drift, strict=True))

    return at(s), max(at(-1.), at(1.))


def bounds(x, dx, i, j):
    delta = [a - b for a, b in zip(x[i], x[j], strict=True)]
    r = [d - LENGTH * floor(d / LENGTH + .5) for d in delta]
    drift = [a - b for a, b in zip(dx[i], dx[j], strict=True)]
    require(all(abs(a) + abs(b) < LENGTH / 2 for a, b in zip(r, drift, strict=True)),
            "image change during shift")
    low, high = envelope(r, drift)
    return low, squared(x[i], x[j]), high


def networks(cells, dx, seeds):
    """Explore the possible graph including every outsider, tracking its two subgraphs."""
    graphs = [defaultdict(list) for _ in range(3)]
    todo, seen = list(seeds), set(seeds)
    while todo:
        i = todo.pop()
        _, neighbours = cells.inside(cells.points[i])
        for j in neighbours:
            if j == i:
                continue
            low, now, high = bounds(cells.points, dx, i, j)
            if low <= LINK**2:
                if j not in seen:
                    todo.append(j)
                    seen.add(j)
                if i < j:
                    for adj, distance2 in zip(graphs, (low, now, high), strict=True):
                        if distance2 <= LINK**2:
                            adj[i].append(j)
                            adj[j].append(i)
    return graphs


def measure(cells, dx, a, b):
    row = {}
    for kind, adj in zip(("possible", "now", "persistent"), networks(cells, dx, a | b), strict=True):
        x, y = majority(adj, a), majority(adj, b)
        row[kind] = dict(joined=joined(x, a, b),
                         groups=[summary(c, a, b) if c else None for c in (x, y)])
    require(row["possible"]["joined"] >= row["now"]["joined"] >= row["persistent"]["joined"],
            "inconsistent bounds")
    return row


def run(key, xyz, speeds, sets, candidates):
    x = catalogue(xyz)
    dx = {i: tuple(v * CAPS[key] / HUBBLE for v in vector)
          for i, vector in zip(x, struct.iter_unpack("<ddd", speeds), strict=True)}
    require(all(isfinite(norm2(v)) for v in dx.values()), "invalid drift")
    maximum = sqrt(max(map(norm2, dx.values())))
    # The extra padding only enlarges the candidate search. The FoF length is unchanged.
    radius = LINK + 2 * maximum + 1.e-10
    cells = Cells(x, LENGTH, radius)
    rows = {str(i): measure(cells, dx, set(sets[str(i)]), set(sets[str(j)])) for i, j in PAIRS}
    intervals = [[i, j, *map(sqrt, bounds(x, dx, i, j))] for i, j in candidates]
    return dict(name=key, cap=CAPS[key], maximum=maximum, radius=radius, pairs=rows, intervals=intervals)


if __name__ == "__main__":
    result = run(sys.argv[1], Path("ordered.bin").read_bytes(), Path("velocities.bin").read_bytes(),
                 json.loads(Path("contributors.json").read_bytes()),
                 json.loads(Path("candidates.json").read_bytes()))
    print(json.dumps(result, sort_keys=True, allow_nan=False))
