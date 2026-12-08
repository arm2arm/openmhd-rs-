"""Exact periodic Voronoi reference for the fixed and moving C02 catalogs."""
from fractions import Fraction
from importlib import import_module
from itertools import product
from math import isqrt

import galaxy_geometry3_general_reference as geometry
from initial_geometry import cell_row, regular_polygons, require


def cycle(vertices):
    """Cyclic order with a deterministic first vertex; the orientation is preserved."""
    start = min(range(len(vertices)), key=vertices.__getitem__)
    return vertices[start:] + vertices[:start]


def oriented_cell(owner, points, winding, polygons):
    row, volume, _ = cell_row(owner, points[owner], polygons)
    faces = []
    for (peer, image), vertices in polygons.items():
        key, sign = geometry.plane_key(owner, peer, image, winding)
        if sign < 0:
            # Translate the right owner's polygon to the left chart and reverse its orientation.
            to_left = tuple(b + w - a for a, b, w in zip(points[owner], points[peer], image))
            vertices = [geometry.sub(v, to_left) for v in reversed(vertices)]
        canonical = cycle(vertices)
        exact = ";".join(",".join(map(str, v)) for v in canonical).encode("ascii")
        faces.append((key, sign, exact))
    return row, volume, faces


class FixedCartesianCover:
    """Oriented periodic cubic cells on the exact centered C02 catalog.

    The six axial neighbours bound the cube of half-width h/2. Every
    lattice displacement is h*m for an integer vector m. The whole cube
    satisfies its bisector because sum(abs(m)) is at most sum(m*m).
    """

    def __init__(self, n, points):
        require(type(n) is int and 1 <= n <= 64 and n & (n - 1) == 0, "power-of-two Cartesian resolution")
        require(len(points) == n**3, "complete stationary Cartesian owner inventory")
        coordinates = [Fraction(2*i+1, 2*n) for i in range(n)]
        for i, position in enumerate(product(coordinates, repeat=3)):
            actual = points.get(f"{73:016x}{i:016x}")
            require(actual == position and all(type(x) is Fraction for x in actual),
                    "exact centered Cartesian generator")
        self.n = n
        self.points = points
        self.winding = dict.fromkeys(points, (0, 0, 0))

    def cell(self, owner):
        polygons = regular_polygons(self.points[owner], self.n)
        return oriented_cell(owner, self.points, self.winding, polygons)


def continued_vertices(planes, identities, seeds):
    indices = {identity: index for index, identity in enumerate(identities)}
    require(len(indices) == len(planes), "unique oriented supports in the new cover")
    for seed in seeds:
        try:
            support = tuple(indices[identity] for identity in seed)
        except KeyError as exc:
            raise ValueError("a prior support has no current periodic image") from exc
        point = geometry.intersection(planes, support)
        require(point is not None, "the current support triple has rank three")
        yield point, support


class PeriodicCover:
    """A finite set of candidate planes, certified from the actual dyadic sites in a unit cube."""

    def __init__(self, n, points, *, original=None, winding=None, translation=(0, 0, 0),
                 dual_proposal=False, previous_supports=None):
        require(type(n) is int and 1 <= n <= 64 and n & (n - 1) == 0, "power-of-two bin count")
        require(len(points) == n**3, "one generator per bin in the original catalog")
        original = points if original is None else original
        self.winding = dict.fromkeys(points, (0, 0, 0)) if winding is None else winding
        require(points.keys() == original.keys() == self.winding.keys(), "persistent endpoint owner inventory")
        self.previous_supports = previous_supports
        self.dual_proposal = dual_proposal
        if self.dual_proposal:
            try:
                import_module("scipy.spatial")
            except ImportError:
                self.dual_proposal = False

        def dyadic(x):
            return type(x) in (int, Fraction) and x.denominator & (x.denominator - 1) == 0

        require(len(translation) == 3 and all(map(dyadic, translation)), "exact bin translation")
        self.n = n
        self.points = points
        for catalog in (points,) if original is points else (original, points):
            for point in catalog.values():
                require(len(point) == 3 and all(dyadic(x) and 0 <= x < 1 for x in point),
                        "exact dyadic generator in the periodic unit cube")
        self.width = max(n, max(x.denominator for point in points.values() for x in point),
                         max(x.denominator for x in translation))
        h = self.width // n
        shift = tuple(int(x*self.width) for x in translation)
        self.sites = {}
        self.bins = {}
        original_bins = set()
        radius2 = 0
        for owner, position in points.items():
            site = tuple(int(x*self.width) for x in position)
            index = tuple(v // h for v in site)
            self.bins.setdefault(index, []).append(owner)
            self.sites[owner] = site
            initial_bin = tuple(int(x*n) for x in original[owner])
            require(initial_bin not in original_bins, "multiple generators in a bin of the original catalog")
            original_bins.add(initial_bin)
            turns = self.winding[owner]
            require(len(turns) == 3 and all(type(i) is int for i in turns), "integer endpoint winding")
            # The translated ORIGINAL bins still tile the torus. Every point in
            # one is within its farthest corner distance of this owner's lifted
            # endpoint. The search below uses the actual, possibly empty bins.
            delta = [v + w*self.width - t - k*h for v, w, t, k in zip(site, turns, shift, initial_bin)]
            radius2 = max(radius2, sum(max(abs(d), abs(h - d))**2 for d in delta))
        require(len(set(self.sites.values())) == len(self.sites), "coincident endpoint generators")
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
            for peer in self.bins.get(tuple(i for _, i in wraps), ()):
                if peer == owner and sum(x != 0 for x in image) <= 1:
                    continue
                d = tuple(b + w*self.width - a for a, b, w in zip(point, self.sites[peer], image))
                squared = geometry.dot(d, d)
                if squared <= self.cutoff:
                    nearby.append(plane(peer, image, tuple(2*x for x in d), squared))
        return planes + sorted(nearby, key=lambda p: (p["other"], p["image"]))

    def polygons(self, owner):
        planes = self.planes(owner)
        surface = identities = None
        if self.previous_supports is not None:
            # The sign distinguishes opposite incidences of a periodic self-image.
            identities = tuple((plane["key"], plane["sign"]) for plane in planes)
            seeds = self.previous_supports.get(owner)
            if seeds is not None:
                try:
                    surface = geometry.certified_surface(
                        planes, self.width, continued_vertices(planes, identities, seeds))
                except ValueError:
                    # A topology change can invalidate the proposed surface.
                    pass
        if surface is None:
            if self.dual_proposal:
                surface = geometry.certify_cell(planes, self.width)
            else:
                surface = geometry.certified_surface(planes, self.width, geometry.exact_vertices(planes))
        vertices, faces, certificate = surface
        require(all(geometry.dot(v, v) <= self.radius_squared for v in vertices),
                "a reference vertex exceeds the generator covering radius")
        polygons = {(plane["other"], plane["image"]): [vertices[k] for k in loop]
                    for plane, loop in faces}
        require(len(polygons) == len(faces), "unique oriented reference faces")
        if identities is not None:
            certificate["support_identities"] = tuple(
                tuple(identities[index] for index in triple)
                for triple in certificate["vertex_support_triples"])
        return polygons, certificate

    def cell(self, owner):
        polygons, certificate = self.polygons(owner)
        row, volume, faces = oriented_cell(owner, self.points, self.winding, polygons)
        row["exact_halfspaces"] = certificate["exact_halfspaces"]
        row["vertex_support_triples"] = certificate["vertex_support_triples"]
        if self.previous_supports is not None:
            row["support_identities"] = certificate["support_identities"]
        return row, volume, faces
