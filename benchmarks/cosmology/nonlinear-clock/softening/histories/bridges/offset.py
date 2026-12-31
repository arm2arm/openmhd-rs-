"""Look for a simultaneous change of connectivity at one specified time."""
import json
from math import remainder, sqrt
from pathlib import Path
import struct

from kinematics import CAPS, HUBBLE, measure, norm2
from links import Cells, LENGTH, LINK, SEARCH, graph, majority, joined, reachable_edges
from links import require, squared, summary


def when(x, dx, edge, separate):
    i, j = edge
    r = [remainder(a - b, LENGTH) for a, b in zip(x[i], x[j], strict=True)]
    v = [a - b for a, b in zip(dx[i], dx[j], strict=True)]
    dot = sum(a*b for a, b in zip(r, v, strict=True))
    if separate and norm2(v):
        return max(-1., min(1., -dot / norm2(v)))
    return -1. if dot <= 0. else 1.


def shifted(x, dx, s, a, b, edge):
    moved = {k: tuple((p + s*v) % LENGTH for p, v in zip(x[k], dx[k], strict=True)) for k in x}
    edges = reachable_edges(Cells(moved, LENGTH, SEARCH), a | b)
    adj = graph(edges, LINK**2)
    groups = [majority(adj, ids) for ids in (a, b)]
    return dict(joined=joined(groups[0], a, b),
                groups=[summary(c, a, b) if c else None for c in groups],
                separation=sqrt(squared(moved[edge[0]], moved[edge[1]])))


def run(data, sets, plan):
    x, dx = {}, {}
    cap = CAPS[plan["key"]]
    for k, *row in struct.iter_unpack("<Q6d", data):
        require(k not in x, "duplicate ID")
        x[k] = tuple(row[:3])
        dx[k] = tuple(v * cap / HUBBLE for v in row[3:])
    a, b = [set(sets[str(k)]) for k in plan["pair"]]
    reference = measure(Cells(x, LENGTH, plan["radius"]), dx, a, b)
    require(reference == plan["bounds"] and reference["persistent"]["joined"]
            != reference["possible"]["joined"], "inconsistent bounds")
    edge = plan["ids"]
    s = when(x, dx, edge, not reference["now"]["joined"])
    return dict(particles=len(x), offset=s * cap, **shifted(x, dx, s, a, b, edge))


if __name__ == "__main__":
    result = run(Path("subset.bin").read_bytes(), json.loads(Path("contributors.json").read_bytes()),
                 json.loads(Path("plan.json").read_bytes()))
    print(json.dumps(result, sort_keys=True))
