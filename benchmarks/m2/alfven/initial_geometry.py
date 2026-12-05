"""Independent Fourier averages for C02 on the original fixed Voronoi cells."""
from collections import Counter
from fractions import Fraction as F
from functools import lru_cache
import hashlib
from itertools import product
import json
import math
import multiprocessing
import struct

import galaxy_geometry3_general_reference as geometry
from fourier_cell import cross, dot, outward_ratio, tau_interval
from oblique_wave import K


def require(condition, message):
    if not condition:
        raise ValueError(message)


def catalog_points(data, n):
    rows = data.decode("ascii").splitlines()
    require(rows and rows[0].split() == "domain periodic 0 0 0 1 1 1".split(), "periodic unit domain")
    points = {}
    for i, line in enumerate(rows[1:]):
        words = line.split()
        owner = f"{73:016x}{i:016x}"
        require(len(words) == 12 and words[:2] == ["cell", owner] and words[5:] == ["0"] * 7, "fixed generator identity or flow")
        position = tuple(F(float(w)) for w in words[2:5])
        require(all(0 <= x < 1 for x in position), "generator outside the unit box")
        points[owner] = position
    require(len(points) == len(set(points.values())) == n**3, "complete distinct generator inventory")
    return points


@lru_cache(maxsize=32)
def degree(radius):
    """Bound the real-axis exponential Taylor remainder by 2^-98."""
    power, factorial, n = radius, 1, 0
    while (power << 98) > factorial:
        n += 1
        power *= radius
        factorial *= n + 1
    return n


@lru_cache(maxsize=4096)
def harmonic(turns):
    """Integrate a simplex using integer coefficients with an outward phase error bound."""
    require(len(turns) == 4 and max(turns) - min(turns) <= 6, "tetrahedral phase span")
    origin = (max(turns) + min(turns) + 1) // 2
    phases = [F(t) - origin for t in turns]
    low, high = tau_interval()
    midpoint = (low + high) / 2
    bits = 120
    scale = 1 << bits
    z = [round(t * midpoint * scale) for t in phases]
    n = degree((max(map(abs, z)) + scale - 1) // scale)
    h = [1] + [0] * n
    for value in z:
        for m in range(1, n + 1):
            h[m] += value * h[m - 1]
    real, imag, denominator = 6, 0, 6
    for m in range(1, n + 1):
        factor = m + 3
        real = (real * factor) << bits
        imag = (imag * factor) << bits
        denominator *= factor
        term = 6 * h[m] if m % 4 in (0, 1) else -6 * h[m]
        if m % 2:
            imag += term
        else:
            real += term
    denominator <<= n * bits
    # exp(i x) is one-Lipschitz on the real line. Its barycentric phase
    # moves by at most the largest change to any one vertex phase.
    error = F(1, 1 << 98) + F(1, 2 * scale) + max(map(abs, phases)) * (high - low) / 2
    # Enclose the unreduced Taylor ratio directly. Reducing the large common
    # denominator before rounding would give the same grid endpoints.
    common = denominator * error.denominator
    offset = denominator * error.numerator
    bounds = []
    for numerator in (real, imag):
        center = numerator * error.denominator
        bounds.extend((outward_ratio(center - offset, common, False),
                       outward_ratio(center + offset, common, True)))
    return tuple(bounds)


def cell_row(owner, position, polygons):
    volume = F(0)
    first = [F(0)] * 3
    weighted = [F(0)] * 4
    origin = dot(K, position) % 1
    vertices = {}
    # Express each rational vertex as integer coordinates over one denominator.
    for vertex in {tuple(v) for cycle in polygons.values() for v in cycle}:
        denominator = math.lcm(*(x.denominator for x in vertex))
        numerators = tuple(x.numerator * (denominator // x.denominator) for x in vertex)
        vertices[vertex] = (numerators, denominator, origin + F(dot(K, numerators), denominator))
    published = []
    for (peer, image), vertices_on_face in sorted(polygons.items()):
        a = vertices_on_face[0]
        numerators_a, denominator_a, phase_a = vertices[tuple(a)]
        for b, c in zip(vertices_on_face[1:-1], vertices_on_face[2:]):
            numerators_b, denominator_b, phase_b = vertices[tuple(b)]
            numerators_c, denominator_c, phase_c = vertices[tuple(c)]
            common = denominator_a * denominator_b * denominator_c
            determinant = dot(numerators_a, cross(numerators_b, numerators_c))
            weight = F(determinant, 6 * common)
            require(weight >= 0, "inward reference face")
            if not weight:
                continue
            phases = tuple(sorted((origin, phase_a, phase_b, phase_c)))
            bounds = harmonic(phases)
            volume += weight
            scale_a = denominator_b * denominator_c
            scale_b = denominator_a * denominator_c
            scale_c = denominator_a * denominator_b
            for k in range(3):
                vertex_sum = (scale_a * numerators_a[k] + scale_b * numerators_b[k]
                              + scale_c * numerators_c[k])
                first[k] += F(weight.numerator * vertex_sum, 4 * common * weight.denominator)
            for k, value in enumerate(bounds):
                weighted[k] += weight * value
        published.append([peer, list(image), [list(map(float, v)) for v in vertices_on_face]])
    require(volume > 0, "nonpositive independent cell")
    means = [outward_ratio(q.numerator * volume.denominator, q.denominator * volume.numerator, bool(i % 2))
             for i, q in enumerate(weighted)]
    require(all(0 <= means[i + 1] - means[i] <= F(1, 1 << 94) for i in (0, 2)), "Fourier enclosure width")
    center = tuple(x / volume for x in first)
    row = dict(id=owner, position=list(map(float, position)), centroid_offset=list(map(float, center)),
               volume=float(volume), harmonic_bounds=list(map(str, means)), polygons=published)
    return row, volume, center


def regular_polygons(position, n):
    h = F(1, n)
    index = tuple(int(x * n) for x in position)
    require(position == tuple((i + F(1, 2)) * h for i in index), "regular generator position")
    polygons = {}
    for axis, sign in product(range(3), (-1, 1)):
        peer = list(index)
        peer[axis] += sign
        image = [0, 0, 0]
        image[axis], peer[axis] = divmod(peer[axis], n)
        peer_id = f"{73:016x}{(peer[0] * n + peer[1]) * n + peer[2]:016x}"
        cycle = []
        for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            corner = [0, 0, 0]
            corner[axis] = sign
            corner[(axis + 1) % 3] = u
            corner[(axis + 2) % 3] = v
            cycle.append(tuple(s * h / 2 for s in corner))
        polygons[peer_id, tuple(image)] = cycle if sign == 1 else cycle[::-1]
    return polygons


def regular_cell(owner, position, n):
    polygons = regular_polygons(position, n)
    row, volume, center = cell_row(owner, position, polygons)
    require(volume == F(1, n)**3 and center == (0, 0, 0), "regular geometry moments")
    return row


def within(value, interval):
    return F(interval[0]) <= value <= F(interval[1])


class JitterGeometry:
    def __init__(self, points, original, reference):
        digest = hashlib.sha256(original).hexdigest()
        require(reference["input_sha256"] == digest and reference["exact_volume_closure"] is True, "G02 geometry origin")
        generators = json.loads(original)["generators"]
        require(len(generators) == len(points) and [g["id"] for g in generators] == list(points), "G02 owner stream")
        for g in generators:
            bits = [struct.pack(">d", x).hex() for x in points[g["id"]]]
            require(bits == g["position_bits"] and g["winding"] == [0, 0, 0], "G02 generator mismatch")
        self.points = points
        self.denominator = max(x.denominator for p in points.values() for x in p)
        self.integer = {owner: tuple(int(x * self.denominator) for x in p) for owner, p in points.items()}
        self.winding = {owner: (0, 0, 0) for owner in points}
        self.cells = {c["id"]: c for c in reference["cells"]}
        require(len(self.cells) == len(reference["cells"]) and self.cells.keys() == points.keys(), "G02 reference cells")
        self.keys = {(a, b, tuple(image)) for a, b, image in (f["key"] for f in reference["faces"])}
        require(len(self.keys) == len(reference["faces"]), "duplicate G02 reference face")

    def cell(self, owner):
        planes = geometry.constraints(owner, self.integer, (self.denominator,) * 3, self.winding)
        old = self.cells[owner]
        certificate = old["certificate"]
        require(certificate["closed_oriented_surface"] is True and len(planes) == certificate["exact_halfspaces"], "G02 halfspace inventory")
        points = []
        for indices in certificate["vertex_support_triples"]:
            require(len(indices) == 3 and all(type(k) is int and 0 <= k < len(planes) for k in indices), "G02 support indices")
            p = geometry.intersection(planes, indices)
            require(p is not None, "singular G02 vertex")
            points.append((p, indices))
        vertices, faces, checked = geometry.certified_surface(planes, self.denominator, points)
        require(all(certificate[k] == value for k, value in checked.items()), "G02 exact surface replay")
        polygons = {}
        for plane, loop in faces:
            key = plane["other"], tuple(plane["image"])
            require(key not in polygons and plane["key"] in self.keys, "G02 face identity")
            polygons[key] = [vertices[i] for i in loop]
        row, volume, center = cell_row(owner, self.points[owner], polygons)
        require(within(volume, old["volume"]) and all(within(center[j], old["centroid"][j]) for j in range(3)), "G02 certified volume and centroid")
        return row


# Each independent Linux worker inherits a read-only copy of the certified input.
_jitter = None


def _one_jitter(owner):
    return _jitter.cell(owner)


def reference(mesh, n, catalog, original=None, measured=None, workers=1):
    global _jitter
    require(n in (8, 16, 32, 64) and type(workers) is int and workers >= 1, "reference resolution and workers")
    points = catalog_points(catalog, n)
    if mesh == "regular":
        require(original is None and measured is None, "unexpected regular geometry inputs")
        cells = [regular_cell(owner, pos, n) for owner, pos in points.items()]
        expected_faces = 3 * n**3
    else:
        require(mesh == "jitter" and n == 8 and original and measured, "jitter8 geometry certificate required")
        _jitter = JitterGeometry(points, original, json.loads(measured))
        expected_faces = len(_jitter.keys)
        try:
            if workers == 1:
                cells = [_jitter.cell(owner) for owner in points]
            else:
                with multiprocessing.get_context("fork").Pool(workers) as pool:
                    cells = list(pool.imap(_one_jitter, points, chunksize=2))
        finally:
            _jitter = None
    uses = Counter()
    windings = dict.fromkeys(points, (0, 0, 0))
    for row in cells:
        for peer, shift, _ in row["polygons"]:
            key, _ = geometry.plane_key(row["id"], peer, shift, windings)
            uses[key] += 1
    require(len(uses) == expected_faces and set(uses.values()) == {2}, "reciprocal reference face coverage")
    require(abs(math.fsum(c["volume"] for c in cells) - 1) <= 1e-14, "box volume")
    return dict(schema="m2c-initial-wave-geometry-v1", mesh=mesh, n=n, catalog_sha256=hashlib.sha256(catalog).hexdigest(),
                g02_reference_sha256=hashlib.sha256(measured).hexdigest() if measured is not None else None,
                faces=expected_faces, cells=cells)
