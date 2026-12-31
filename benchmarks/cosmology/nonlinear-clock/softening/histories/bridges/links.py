"""Measure majority connectivity of two fixed ID sets in a periodic FoF graph."""
from collections import defaultdict, deque
from itertools import product
import json
from math import sqrt
from pathlib import Path
import struct

from spatial import Cells


LENGTH = 100.0
LINK = 0.2 * LENGTH / 64
SEARCH = 1.5 * LINK
PAIRS = ((742, 234278), (5580, 1549))


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def squared(x, y):
    raw = (abs(u - v) for u, v in zip(x, y, strict=True))
    return sum(min(r, LENGTH - r)**2 for r in raw)


def catalogue(records):
    points = {}
    last = -1
    for key, x, y, z in struct.iter_unpack("<Qddd", records):
        require(key > last, "unordered or duplicate ID")
        points[key] = (x, y, z)
        last = key
    require(len(points) == 64**3, "missing particle")
    return points


def reachable_edges(cells, seeds):
    """Include every component touching a seed, without cutting out a spatial aperture."""
    todo = list(seeds)
    visited = set(seeds)
    edges = []
    while todo:
        i = todo.pop()
        x = cells.points[i]
        rows = [[(k + d) % cells.side for d in (-1, 0, 1)] for k in cells.cell(x)]
        for row in product(*rows):
            for j in cells.cells.get(row, ()):
                if i == j:
                    continue
                d2 = squared(x, cells.points[j])
                if d2 <= SEARCH**2:
                    if i < j:
                        edges.append((d2, i, j))
                    if j not in visited:
                        visited.add(j)
                        todo.append(j)
    return sorted(edges)


def graph(edges, limit, inclusive=True):
    adj = defaultdict(list)
    for d2, i, j in edges:
        if d2 > limit or (not inclusive and d2 == limit):
            break
        adj[i].append(j)
        adj[j].append(i)
    return adj


def flood(adj, start, skip=None):
    """Return one component and the edges of its breadth-first spanning tree."""
    todo = deque([start])
    seen, tree = {start}, []
    while todo:
        i = todo.popleft()
        for j in adj[i]:
            if j in seen:
                continue
            edge = (min(i, j), max(i, j))
            if edge == skip:
                continue
            seen.add(j)
            todo.append(j)
            tree.append(edge)
    return seen, tree


def majority(adj, ids):
    left = set(ids)
    while len(left) * 2 > len(ids):
        component, _ = flood(adj, min(left))
        if 2 * len(component & ids) > len(ids):
            return component
        left -= component
    return set()


def summary(component, a, b):
    return dict(leader=min(component), size=len(component),
                primary=len(component & a), secondary=len(component & b))


def joined(component, a, b):
    return 2 * len(component & a) > len(a) and 2 * len(component & b) > len(b)


def transition(edges, a, b):
    """Kruskal order with explicit members of each disjoint set."""
    owner, members = {}, {}
    for d2, i, j in edges:
        left, right = owner.setdefault(i, i), owner.setdefault(j, j)
        if left == right:
            continue
        x, y = members.setdefault(left, {i}), members.setdefault(right, {j})
        if joined(x | y, a, b):
            below = majority(graph(edges, d2, False), a)
            at = majority(graph(edges, d2), a)
            require(not joined(below, a, b) and joined(at, a, b), "transition mismatch")
            return dict(ids=[i, j], distance=sqrt(d2), margin=sqrt(d2) - LINK,
                        ties=sum(d == d2 for d, _, _ in edges),
                        sides=[summary(c, a, b) for c in (x, y)])
        if len(x) < len(y):
            left, right, x, y = right, left, y, x
        x.update(y)
        for k in y:
            owner[k] = left
        del members[right]
    return None


def cuts(adj, component, a, b):
    """Every bridge belongs to any spanning tree, so only its edges need deletion."""
    result = []
    _, tree = flood(adj, min(component))
    for edge in sorted(tree):
        left, _ = flood(adj, edge[0], edge)
        if edge[1] in left:
            continue
        right = component - left
        if not (joined(left, a, b) or joined(right, a, b)):
            result.append(dict(ids=list(edge), sides=[summary(c, a, b) for c in (left, right)]))
    return result


def measure(cells, a, b, coarse=False):
    require(a and b and not a & b, "invalid or overlapping sets")
    edges = reachable_edges(cells, a | b)
    adj = graph(edges, LINK**2)
    x, y = majority(adj, a), majority(adj, b)
    require(x and y, "missing majority")
    if coarse:
        require(x == a and y == b, "wrong coarse contributors")
    event = transition(edges, a, b)
    require((x == y) == (event is not None and event["margin"] <= 0), "inconsistent join")
    return dict(at_link=[summary(c, a, b) for c in (x, y)], joined=x == y, transition=event,
                edges=len(edges), cuts=cuts(adj, x, a, b) if x == y else [])


def run(records, contributors, name):
    cells = Cells(catalogue(records), LENGTH, SEARCH)
    results = {}
    for i, j in PAIRS:
        a, b = [contributors[str(k)] for k in (i, j)]
        require(all(v == sorted(set(v)) and v[0] == k for k, v in ((i, a), (j, b))),
                "invalid contributors")
        results[str(i)] = measure(cells, set(a), set(b), name == "eps020-coarse")
    return dict(name=name, pairs=results, link=LINK, search=SEARCH)


if __name__ == "__main__":
    import sys

    rows = Path("ordered.bin").read_bytes()
    sets = json.loads(Path("contributors.json").read_bytes())
    print(json.dumps(run(rows, sets, sys.argv[1]), sort_keys=True, allow_nan=False))
