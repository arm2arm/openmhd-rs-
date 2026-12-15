"""Recover sub-ulp B01 faces from the exact dyadic sites in the saved snapshot."""
from fractions import Fraction as F
from itertools import combinations, product
import math
from pathlib import Path
import struct
import sys

import numpy as np

from replay import require

HERE = Path(__file__).resolve().parent
sys.path.extend([str(HERE.parent), str(HERE.parents[3]/"scripts")])
from jitter_geometry import PeriodicCover, geometry


def encoded_coordinate(value, scale):
    """Match leading-bit division on unreduced homogeneous integers."""
    numerator = value * scale
    require(numerator.denominator == 1 and scale > 0, "inconsistent homogeneous scale")
    a = abs(numerator.numerator)
    u = max(0, a.bit_length()-53)
    v = max(0, scale.bit_length()-53)
    return math.copysign(math.ldexp((a >> u)/(scale >> v), u-v), numerator.numerator)


def encodings(point, planes, width):
    """Include every independent choice of three active bisectors."""
    d = math.lcm(*(x.denominator for x in point))
    coordinates = tuple(int(x*d)*width for x in point)
    active = geometry.active_supports(planes, (coordinates, d))
    scales = {abs(geometry.det([planes[k]["n"] for k in triple]))*width
              for triple in combinations(active, 3)}
    scales.discard(0)
    require(scales, "vertex without three independent bisectors")
    return {struct.pack(">3d", *(encoded_coordinate(x, scale) for x in point)) for scale in scales}


def triangle_areas(exact, rounded, planes, width):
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
    possible = [encodings(v, planes, width) for v in exact]
    words = [struct.pack(">3d", *v) for v in rounded]
    for k in range(n):
        if all(word in possible[(j+k) % n] for j, word in enumerate(words)):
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
            polygons, _ = cover.polygons(owner)
            cache[owner] = (polygons, cover.planes(owner))
        polygons, planes = cache[owner]
        require(key in polygons, "absent exact face")
        span = slice(ends[idx]-counts[idx], ends[idx])
        yield span, triangle_areas(polygons[key], vertices[span], planes, cover.width)
