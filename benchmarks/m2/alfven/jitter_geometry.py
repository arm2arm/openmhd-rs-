"""Exact periodic Voronoi reference for the one-generator-per-bin C02 jitter catalogs."""
from fractions import Fraction
from itertools import product
from math import isqrt

import galaxy_geometry3_general_reference as geometry
from initial_geometry import cell_row, require


def cycle(vertices):
    """Cyclic order with a deterministic first vertex; the orientation is preserved."""
    start = min(range(len(vertices)), key=vertices.__getitem__)
    return vertices[start:] + vertices[:start]


class PeriodicCover:
    """A finite set of candidate planes, certified from the actual dyadic sites in a unit cube."""

    def __init__(self, n, points):
        require(type(n) is int and 1 <= n <= 64 and n & (n - 1) == 0, "power-of-two bin count")
        require(len(points) == n**3, "one generator per bin")
        for point in points.values():
            require(len(point) == 3 and all(isinstance(x, (int, Fraction)) and 0 <= x < 1
                    and x.denominator & (x.denominator - 1) == 0 for x in point),
                    "exact dyadic generator in the periodic unit cube")
        self.n = n
        self.points = points
        self.width = max(n, max(x.denominator for point in points.values() for x in point))
        h = self.width // n
        self.sites = {}
        self.bins = {}
        self.winding = dict.fromkeys(points, (0, 0, 0))
        radius2 = 0
        for owner, position in points.items():
            site = tuple(x.numerator * (self.width // x.denominator) for x in position)
            index = tuple(v // h for v in site)
            require(index not in self.bins, "multiple generators in a bin")
            self.bins[index] = owner
            self.sites[owner] = site
            # The farthest corner of this bin bounds its distance to its generator.
            radius2 = max(radius2, sum(max(v % h, h - v % h)**2 for v in site))
        self.radius_squared = Fraction(radius2, self.width**2)
        self.cutoff = 4 * radius2
        self.step = h
        # Bins k apart have a minimum axial separation max(0, |k|-1) h.
        reach = min(2*n - 1, isqrt(self.cutoff) // h + 1)
        offsets = range(-reach, reach + 1)
        self.offsets = [shift for shift in product(offsets, repeat=3)
                        if sum(max(0, abs(k) - 1)**2 for k in shift) * h*h <= self.cutoff]

    def planes(self, owner):
        point = self.sites[owner]
        index = tuple(x // self.step for x in point)
        planes = []

        def plane(peer, image, normal, height):
            key, sign = geometry.plane_key(owner, peer, image, self.winding)
            return dict(n=normal, h=height, key=key, sign=sign, other=peer, image=image)

        for axis in range(3):
            for sign in (-1, 1):
                image = tuple(sign if a == axis else 0 for a in range(3))
                planes.append(plane(owner, image, tuple(2*x for x in image), self.width))
        nearby = []
        for shift in self.offsets:
            wraps = [divmod(i+k, self.n) for i, k in zip(index, shift)]
            image = tuple(w for w, _ in wraps)
            if any(abs(w) > 1 for w in image):
                continue
            peer = self.bins[tuple(i for _, i in wraps)]
            if peer == owner and sum(x != 0 for x in image) <= 1:
                continue
            d = tuple(b + w*self.width - a for a, b, w in zip(point, self.sites[peer], image))
            squared = geometry.dot(d, d)
            if squared <= self.cutoff:
                nearby.append(plane(peer, image, tuple(2*x for x in d), squared))
        return planes + sorted(nearby, key=lambda p: (p["other"], p["image"]))

    def polygons(self, owner):
        planes = self.planes(owner)
        vertices, faces, certificate = geometry.certified_surface(
            planes, self.width, geometry.exact_vertices(planes))
        require(all(geometry.dot(v, v) <= self.radius_squared for v in vertices),
                "a reference vertex exceeds the generator covering radius")
        polygons = {(plane["other"], plane["image"]): [vertices[k] for k in loop]
                    for plane, loop in faces}
        require(len(polygons) == len(faces), "unique oriented reference faces")
        return polygons, certificate

    def cell(self, owner):
        polygons, certificate = self.polygons(owner)
        row, volume, _ = cell_row(owner, self.points[owner], polygons)
        row["exact_halfspaces"] = certificate["exact_halfspaces"]
        row["vertex_support_triples"] = certificate["vertex_support_triples"]
        faces = []
        for (peer, image), vertices in polygons.items():
            key, sign = geometry.plane_key(owner, peer, image, self.winding)
            if sign < 0:
                # Translate the right owner's polygon to the left chart and reverse its orientation.
                to_left = tuple(b + w - a for a, b, w in zip(self.points[owner], self.points[peer], image))
                vertices = [geometry.sub(v, to_left) for v in reversed(vertices)]
            canonical = cycle(vertices)
            exact = ";".join(",".join(map(str, v)) for v in canonical).encode("ascii")
            faces.append((key, sign, exact))
        return row, volume, faces
