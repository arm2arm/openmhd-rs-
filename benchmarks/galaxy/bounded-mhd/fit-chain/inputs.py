"""Reconstruct the four synthetic designs using exact scaled coordinates."""

from fractions import Fraction
from hashlib import sha256
import json
from math import factorial, prod
from pathlib import Path

from chain import Design, retained_indices


GRAPH_SHA256 = "ed36f289e8da746c5732ecee26c43aa33a9838d0063c0fa6247f00669bd35a9f"
P2 = ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (2, 0, 0),
      (0, 2, 0), (0, 0, 2), (1, 1, 0), (1, 0, 1), (0, 1, 1))
P3 = tuple((x, y, degree - x - y)
           for degree in range(4) for x in range(degree, -1, -1)
           for y in range(degree - x, -1, -1))


def _graph(name):
    raw = Path(__file__).with_name("graphs.json").read_bytes()
    if sha256(raw).hexdigest() != GRAPH_SHA256:
        raise ValueError("graphs.digest")
    return json.loads(raw)[name]


def _supports(graph, points):
    adj = [set() for _ in points]
    for i, j in graph["edges"]:
        adj[i].add(j)
        adj[j].add(i)
    for rings, radius in graph["attempts"]:
        seen = {0}
        for _ in range(rings):
            seen |= {j for i in seen for j in adj[i]}
        # Visit all intermediate neighbours before applying the squared radius.
        owners = [i for i in sorted(seen) if sum(x * x for x in points[i]) <= radius**2]
        yield dict(rings=rings, radius=radius, owners=owners)


def _wall_rows(powers, offsets, components):
    """Equate coefficients of the free factorial monomials on each plane."""
    for axis, offset in enumerate(offsets):
        traces = [(0, 0)]
        if components == 3:
            traces = [(k, 0) for k in range(3) if k != axis] + [(axis, 1)]
        for channel, derivative in traces:
            groups = {}
            for j, powers_j in enumerate(powers):
                n = powers_j[axis] - derivative
                if n < 0:
                    continue
                key = powers_j[:axis] + powers_j[axis + 1:]
                if key not in groups:
                    groups[key] = [0] * (len(powers) * components)
                groups[key][channel * len(powers) + j] = offset**n / factorial(n)
            for row in groups.values():
                yield tuple(row)


def _observation(point, powers, components, channel):
    block = [prod(x**n / factorial(n) for x, n in zip(point, indices, strict=True))
             for indices in powers]
    row = [0] * (len(block) * components)
    row[channel * len(block):(channel + 1) * len(block)] = block
    return tuple(row)


def assemble(case):
    corner = case in ("scalar", "vector")
    graph = _graph("corner" if corner else case)
    components = 3 if case == "vector" else 1
    powers = P3 if case == "scalar" else P2
    points = [tuple(map(Fraction, point)) for point in graph["points"]]
    offsets = tuple(map(Fraction, graph["offsets"]))
    attempts = list(_supports(graph, points))
    owners = attempts[-1]["owners"]
    expected = [8, 10, 12] if case == "interior" else [7 if corner else 12]
    if [len(a["owners"]) for a in attempts] != expected or owners != list(range(expected[-1])):
        raise ValueError("support.order")

    raw = tuple(_wall_rows(powers, offsets, components))
    keep = retained_indices(raw)
    retained = tuple(raw[i] for i in keep)
    p = components * len(powers)
    d = p - len(keep)
    if (len(raw), d) != {"scalar": (30, 1), "vector": (45, 3)}.get(case, (0, 10)):
        raise ValueError("constraints.rank")
    for a in attempts[:-1]:
        if len(a["owners"]) * components >= d + 2 * components:
            raise ValueError("support.early")
        a["reason"] = "surplus"

    order = [(c, i) for c in range(components) for i in owners]
    matrix = tuple(_observation(points[i], powers, components, c) for c, i in order)
    weights = tuple(Fraction(1) / (1 + sum(x * x for x in points[i])) for _, i in order)
    design = Design(keep, retained, matrix, weights, tuple(range(d)), components)
    # Keep the original trace indices and observation slots in the input record.
    inputs = dict(case=case, powers=powers, raw_L=raw, retained=keep, attempts=attempts,
                  observations=order, M=matrix, W_squared=weights, ids=design.ids)
    return design, inputs
