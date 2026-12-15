"""Recover sub-ulp B01 faces from the exact dyadic sites in the saved snapshot."""
from fractions import Fraction as F
from itertools import product
import math
from pathlib import Path
import sys

import numpy as np

from replay import require

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent), str(HERE.parents[3]/"scripts")])
from jitter_geometry import PeriodicCover, geometry


def triangle_areas(exact, rounded):
    """Align the oriented cycle while retaining the exact edge differences."""
    n = len(exact)
    require(n == len(rounded) >= 3, "different exact polygon size")
    center = tuple(sum(axis)/n for axis in zip(*exact))
    edges = [geometry.sub(p, center) for p in exact]
    areas = []
    for a, b in zip(edges, edges[1:]+edges[:1]):
        normal = geometry.cross(a, b)
        area = .5*math.hypot(*map(float, normal))
        require(area > 0 and math.isfinite(area), "degenerate exact triangle")
        areas.append(area)
    points = np.asarray(exact, dtype=float)
    for k in range(n):
        if np.array_equal(np.roll(points, -k, axis=0), rounded):
            return np.roll(areas, -k)
    raise ValueError("rounded oriented cycle differs from exact face")


def certified_fans(position, turns, left, right, images, counts, vertices, missing):
    """Rebuild only the affected cells with a full periodic covering certificate."""
    require(len(position) == 512, "W40 catalogue size")
    sites = {i: tuple(F(float(x)) for x in p) for i, p in enumerate(position)}
    winding = {i: tuple(map(int, row)) for i, row in enumerate(turns)}
    # Any common translation preserves the original tiling. Anchor the
    # cover on one lifted site to keep the certified search small.
    original = dict(enumerate(product([F(2*i+1, 16) for i in range(8)], repeat=3)))
    shift = tuple(x + w - y for x, w, y in zip(sites[0], winding[0], original[0]))
    cover = PeriodicCover(8, sites, original=original, winding=winding, translation=shift)
    cache = {}
    ends = np.cumsum(counts)
    for idx in missing:
        owner = int(left[idx])
        key = (int(right[idx]), tuple(map(int, images[idx])))
        if owner not in cache:
            cache[owner], _ = cover.polygons(owner)
        require(key in cache[owner], "absent exact face")
        span = slice(ends[idx]-counts[idx], ends[idx])
        yield span, triangle_areas(cache[owner][key], vertices[span])
