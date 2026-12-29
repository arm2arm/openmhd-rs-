"""Direct and indirect contacts between fixed particle sets on four clocks."""
from collections import deque
import json
from pathlib import Path
import math
import sys

from ledger import BOX, CLOCKS, LINK, require


def contacts(a, b, points, neighbors):
    """Fixed ID sets, a point lookup and a periodic adjacency query."""
    require(a and b and not a.intersection(b), "need disjoint, nonempty ID sets")
    nearest, direct = None, 0
    for i in a:
        for j in b:
            d2 = 0.
            for x, y in zip(points[i], points[j]):
                d = abs(x-y)
                d = min(d, BOX-d)
                d2 += d*d
            direct += d2 <= LINK*LINK
            if nearest is None or (d2, i, j) < nearest:
                nearest = d2, i, j

    queue = deque(sorted(a))
    previous = dict.fromkeys(a)
    chain = None
    while queue:
        i = queue.popleft()
        if i in b:
            chain = []
            while i is not None:
                chain.append(i)
                i = previous[i]
            chain.reverse()
            break
        for j in sorted(neighbors(i)):
            if j not in previous:
                queue.append(j)
                previous[j] = i
    require(bool(direct) == (chain is not None and len(chain) == 2), "inconsistent edge query")
    return dict(closest=nearest[1:], distance=math.sqrt(nearest[0]), direct=direct, chain=chain)


def review(root, report):
    import numpy as np
    from scipy.spatial import cKDTree
    from catalogs import read, records, full
    from ledger import partition

    rows = records()
    catalogs = {}
    for key in CLOCKS:
        case = "eps020-"+key
        folder, _, row = rows[case]
        state = read(root/folder, row)
        ids = state["id"].tolist()
        x = np.column_stack([state[k] for k in "xyz"])
        labels = full.fof_labels(x, state["mass"], state["id"], BOX, 0.2).tolist()
        require(partition(ids, x.tolist(), labels) == report["partitions"][case], "partition changed")
        catalogs[key] = (ids, x, labels)

    def members(key, leader):
        ids, _, labels = catalogs[key]
        group = labels[ids.index(leader)]
        return {i for i, g in zip(ids, labels) if g == group}

    pair = report["pairs"]["eps020_coarse_local"]
    results = {}
    for target in pair["right"]:
        if target["leader"] not in pair["mergers"] or target["bin"] != "256":
            continue
        dest = members("local", target["leader"])
        sources = sorted(target["dominated"], key=lambda g: (-g["size"], g["leader"]))
        a, b = [members("coarse", g["leader"]) & dest for g in sources]
        require([len(a), len(b)] == [g["shared"] for g in sources], "wrong fixed intersections")
        clocks = {}
        for key, (ids, x, _) in catalogs.items():
            index = {i: k for k, i in enumerate(ids)}
            points = {i: x[index[i]].tolist() for i in a | b}
            tree = cKDTree(x, boxsize=BOX)

            def neighbors(i):
                return [ids[j] for j in tree.query_ball_point(x[index[i]], LINK)]

            clocks[key] = contacts(a, b, points, neighbors)
        require(clocks["coarse"]["chain"] is None and clocks["local"]["chain"] is not None,
                "connections disagree with FoF")
        results[str(target["leader"])] = dict(sources=sources, clocks=clocks)
    require(set(results) == {"741", "1550"}, "changed merger inventory")
    return results


if __name__ == "__main__":
    import gzip

    with gzip.open(sys.argv[2]) as stream:
        report = json.load(stream)
    print(json.dumps(review(Path(sys.argv[1]), report), sort_keys=True, indent=2, allow_nan=False))
