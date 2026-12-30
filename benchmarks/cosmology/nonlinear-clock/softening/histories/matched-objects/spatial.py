"""Independent REANA count of the particles inside each periodic aperture."""
from collections import defaultdict
from hashlib import sha256
from itertools import product
import json
from math import floor, pi
from pathlib import Path
import struct


def fingerprint(ids):
    values = sorted(ids)
    return [len(values), sha256(struct.pack(f"<{len(values)}Q", *values)).hexdigest()]


class Cells:
    """Use a periodic cell width greater than the largest radius."""

    def __init__(self, points, length, radius):
        self.side = floor(length / radius)
        if self.side < 3 or not 0 < radius < length/self.side:
            raise ValueError("invalid box or radius")
        self.length = length
        self.radius = radius
        self.points = points
        self.cells = defaultdict(list)
        for key, x in points.items():
            self.cells[self.cell(x)].append(key)

    def cell(self, x):
        if len(x) != 3 or not all(0 <= v < self.length for v in x):
            raise ValueError("position outside box")
        return tuple(min(self.side-1, floor(v*self.side/self.length)) for v in x)

    def centre(self, ids):
        """Median of coordinates shifted into a box centred at the anchor."""
        answer = []
        for axis in range(3):
            start = self.points[ids[0]][axis]
            coords = []
            for key in ids:
                dx = self.points[key][axis] - start
                if dx >= self.length/2:
                    dx -= self.length
                elif dx < -self.length/2:
                    dx += self.length
                coords.append(dx)
            coords.sort()
            middle = (coords[(len(ids)-1)//2] + coords[len(ids)//2])/2
            answer.append((middle+start) % self.length)
        return answer

    def inside(self, centre):
        around = [[(i+d) % self.side for d in (-1, 0, 1)] for i in self.cell(centre)]
        outer, inner = [], []
        for cell in product(*around):
            for key in self.cells.get(cell, ()):
                d2 = 0.
                for v, c in zip(self.points[key], centre):
                    dx = abs(v-c)
                    d2 += min(dx, self.length-dx)**2
                if d2 <= self.radius**2:
                    outer.append(key)
                    if d2 <= (self.radius/2)**2:
                        inner.append(key)
        return inner, outer


def run(rows, anchors):
    data = {}
    last = -1
    for key, x, y, z in struct.iter_unpack("<Qddd", rows):
        if key <= last:
            raise ValueError("unordered IDs")
        data[key] = (x, y, z)
        last = key
    if len(data) != 64**3 or len(anchors) != 110:
        raise ValueError("incomplete catalogue")
    cells = Cells(data, 100., 100.*(3*256/(800*pi*len(data)))**(1/3))
    result = {}
    for key, entry in anchors.items():
        ids = entry["ids"]
        if not (128 <= len(ids) < 512 and ids[0] == int(key) and sorted(set(ids)) == ids):
            raise ValueError("invalid anchor")
        small, large = cells.inside(cells.centre(ids))
        fixed = cells.inside(entry["coarse_centre"])[1]
        result[key] = list(map(fingerprint, (small, large, fixed)))
    return result


if __name__ == "__main__":
    result = run(Path("ordered.bin").read_bytes(), json.loads(Path("anchors.json").read_bytes()))
    print(json.dumps(result, sort_keys=True))
