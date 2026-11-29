"""Exact owner charts for the F01 reference at four times over one box crossing."""

from fractions import Fraction as F

if __package__:
    from .one_box import FLOW, reference
else:
    from one_box import FLOW, reference

SITE = (F(31, 32), F(5, 16), F(1, 8))
HALF = F(3, 64)
TIMES = (F(0), F(1, 4), F(1, 2), F(1))
BOX_FACES = ((0, 4, 6, 2), (1, 3, 7, 5), (0, 1, 5, 4), (2, 6, 7, 3),
             (0, 2, 3, 1), (4, 5, 7, 6))
CLIPPED_FACES = (BOX_FACES[0], (1, 3, 9, 8, 5), BOX_FACES[2], (2, 6, 7, 9, 3),
                 BOX_FACES[4], (4, 5, 8, 7, 6), (7, 8, 9))


def chart(motion, time, shape):
    t, a = F(time), HALF
    if motion not in ("fixed", "comoving", "deforming") or not 0 <= t <= 1:
        raise ValueError("unsupported F01 motion or time")
    drift = {"fixed": (0, 0, 0), "comoving": FLOW, "deforming": (F(1, 8), 0, F(-1, 16))}
    site = tuple(x + t * w for x, w in zip(SITE, drift[motion]))
    # Six axial neighbours, plus a seventh diagonal neighbour for the clipped cell.
    # For diagonal neighbour (r,r,r), the face is x+y+z=3r/2 in the owner's chart.
    half = (a, a, a)
    if shape == "box":
        half = (a, a * F(3, 4), a * (F(5, 4) + (t / 4 if motion == "deforming" else 0)))
        faces = BOX_FACES
    elif shape == "corner":
        faces = CLIPPED_FACES
    else:
        raise ValueError("unsupported Voronoi cell")
    vertices = [tuple(h if bits & (1 << j) else -h for j, h in enumerate(half))
                for bits in range(8)]
    neighbors = [tuple(2 * half[j] * sign if i == j else 0 for i in range(3))
                 for j in range(3) for sign in (-1, 1)]
    if shape == "corner":
        r = a * (F(4, 3) + (t / 6 if motion == "deforming" else 0))
        edge = 3 * r / 2 - 2 * a
        vertices = vertices[:7] + [(edge, a, a), (a, edge, a), (a, a, edge)]
        neighbors.append((r, r, r))

    def absolute(p):
        return [str(q + z) for q, z in zip(site, p)]

    return {"id": shape, "site": list(map(str, site)), "neighbors": list(map(absolute, neighbors)),
            "vertices": list(map(absolute, vertices)), "outward_faces": faces}


def compute(name):
    motion, mean = name.split("-")
    rows = []
    for t in TIMES:
        # Each shape is its own local embedding. They do not form a common mesh.
        for shape in ("box", "corner"):
            geometry = chart(motion, t, shape)
            snapshot = {"schema": "openmhd-f01-cells-v1", "time": str(t), "mean": mean,
                        "cells": [geometry]}
            rows.append({"geometry": geometry, "reference": reference(snapshot)})
    return {"schema": "openmhd-f01-one-box-fixtures-v1", "case": name, "motion": motion,
            "mean": mean, "snapshots": rows}
