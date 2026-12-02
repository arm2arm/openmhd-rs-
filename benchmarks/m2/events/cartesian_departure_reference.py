"""Exact one-sided oriented face moments at a periodic Cartesian epoch."""
import argparse
from dataclasses import dataclass
from fractions import Fraction as Q
import gzip
import hashlib
from itertools import combinations, product
import json
import math
from pathlib import Path
import re


AXES = range(3)
ZERO = (Q(0),) * 3
MONOMIALS = ((), (0,), (1,), (2,), (0, 0), (0, 1), (0, 2), (1, 1), (1, 2), (2, 2))
MONOMIAL_INDEX = {m: i for i, m in enumerate(MONOMIALS)}
OFFSETS = tuple(s for s in product((-1, 0, 1), repeat=3) if any(s))
ZERO_MOMENTS = (ZERO,) * len(MONOMIALS)
SCHEMA = "openmhd-c02-cartesian-departure-reference-v1"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def exact_word(word):
    value = float(word)
    require(math.isfinite(value), "finite binary64 input")
    return Q(value)


def scale(vector, factor):
    return tuple(x * factor for x in vector)


def add(a, b):
    return tuple(x + y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def axis(k, value=1):
    return tuple(Q(value) if j == k else Q(0) for j in AXES)


def split_affine(lines, choose):
    """Split an envelope of affine line endpoint values at exact crossings."""
    cuts = {Q(0), Q(1)}
    for (a0, a1), (b0, b1) in combinations(lines, 2):
        rise = (a1 - a0) - (b1 - b0)
        if rise:
            crossing = (b0 - a0) / rise
            if 0 < crossing < 1:
                cuts.add(crossing)
    cuts = sorted(cuts)
    for lo, hi in zip(cuts, cuts[1:]):
        half = (hi + lo) / 2
        line = choose(lines, key=lambda a: a[0] + (a[1] - a[0]) * half)
        yield lo, hi, (line[0], line[1] - line[0])


def edge_integrals(start, end, lines, choose):
    """Integrate 1, x and xx against the selected affine envelope on [0,1]."""
    coordinates = tuple((x, y - x) for x, y in zip(start, end))
    result = [Q(0)] * len(MONOMIALS)
    for lo, hi, rate in split_affine(lines, choose):
        for i, factors in enumerate(MONOMIALS):
            coeff = list(rate)
            for k in factors:
                a, b = coordinates[k]
                coeff = [
                    (a * coeff[j] if j < len(coeff) else 0)
                    + (b * coeff[j - 1] if j else 0)
                    for j in range(len(coeff) + 1)
                ]
            result[i] += sum(c * (hi**k - lo**k) / k for k, c in enumerate(coeff, 1))
    return result


@dataclass(frozen=True)
class Site:
    id: str
    position: tuple
    velocity: tuple


@dataclass(frozen=True)
class Catalog:
    anchor: tuple
    width: tuple
    axes: tuple
    cells: dict

    @classmethod
    def from_bytes(cls, body):
        lines = iter(body.decode("ascii").splitlines())
        header = next(lines, "").split()
        require(len(header) == 8 and header[:2] == ["domain", "periodic"], "periodic Cartesian catalog")
        anchor, width = tuple(map(exact_word, header[2:5])), tuple(map(exact_word, header[5:]))
        require(all(w > 0 for w in width), "positive periodic width")
        rows = []
        seen = set()
        for line in lines:
            tokens = line.split()
            require(len(tokens) == 12 and tokens[0] == "cell"
                    and re.fullmatch(r"[a-f0-9]{32}", tokens[1]), "canonical site row")
            position = tuple(map(exact_word, tokens[2:5]))
            require(tokens[5:8] == ["0"] * 3 and exact_word(tokens[11]) == 0,
                    "initial epoch winding and sound-speed placeholder")
            require(tokens[1] not in seen and all(a <= x < a + w for a, x, w in zip(anchor, position, width)),
                    "unique owner and canonical coordinates")
            seen.add(tokens[1])
            rows.append(Site(tokens[1], position, tuple(map(exact_word, tokens[8:11]))))
        require(rows, "nonempty Cartesian catalog")
        axes = tuple(tuple(sorted({s.position[k] for s in rows})) for k in AXES)
        addresses = tuple({v: i for i, v in enumerate(coords)} for coords in axes)
        cells = {tuple(addresses[k][s.position[k]] for k in AXES): s for s in rows}
        require(len(cells) == len(rows) == math.prod(map(len, axes)), "complete Cartesian product")
        return cls(anchor, width, axes, cells)

    def neighbour(self, index, offset, sign):
        lifted = [divmod(i + o, len(self.axes[k])) for k, (i, o) in enumerate(zip(index, offset))]
        image, peer_index = tuple(zip(*lifted))
        cell, peer = self.cells[index], self.cells[peer_index]
        displacement = tuple(b + n * w - a for a, b, n, w in zip(cell.position, peer.position, image, self.width))
        return peer.id, image, displacement, scale(sub(peer.velocity, cell.velocity), sign)


def normal_plane_velocity(plane, x):
    _, _, distance, rate = plane
    return scale(distance, dot(rate, sub(distance, x)) / dot(distance, distance))


def edge_bound(other, x, velocity, transverse):
    _, _, distance, rate = other
    projection = dot(distance, transverse)
    require(projection != 0, "nonzero transverse Cartesian support")
    return (dot(rate, sub(distance, x)) - dot(distance, velocity)) / projection


def face_edge(x, low, high, free):
    return tuple(low[k] if k == free else x[k] for k in AXES), tuple(
        high[k] if k == free else x[k] for k in AXES
    )


def positive_face(offset, planes, low, high):
    """Normal transport and clipped-edge transport on a positive rectangle."""
    face = planes[offset]
    distance, rate = face[2:]
    normal_axis = next(k for k in AXES if offset[k])
    normal = axis(normal_axis, offset[normal_axis])
    normal_rate = tuple(rate[k] / abs(distance[normal_axis]) if k != normal_axis else Q(0) for k in AXES)
    center = scale(distance, Q(1, 2))
    tangent = [k for k in AXES if k != normal_axis]

    def moment(powers):
        value = center[normal_axis] ** powers.count(normal_axis)
        for k in tangent:
            e = powers.count(k) + 1
            value *= (high[k] ** e - low[k] ** e) / e
        return value

    # In-plane divergence of the affine normal transport is zero.
    # The normal coordinate rate is (d'·d - d'·x)/d_normal.
    def integrand_rate(m):
        return (dot(rate, distance) * moment(m)
                - sum(rate[k] * moment(m + (k,)) for k in AXES)) / distance[normal_axis]

    values = tuple(moment(m) for m in MONOMIALS)
    derivatives = []
    for m in MONOMIALS:
        count = m.count(normal_axis)
        frame = list(m)
        if count:
            frame.remove(normal_axis)
        derivatives.append(count * integrand_rate(tuple(frame)) if count else Q(0))

    for fixed, free in (tangent, tangent[::-1]):
        length = high[free] - low[free]
        for side, bound in ((-1, low[fixed]), (1, high[fixed])):
            transverse = axis(fixed, side)
            neighbour = planes[transverse]
            diagonal = planes[add(offset, transverse)]
            center_on_edge = tuple(bound if k == fixed else center[k] for k in AXES)
            start, end = face_edge(center_on_edge, low, high, free)
            lines = [
                tuple(edge_bound(p, x, normal_plane_velocity(face, x), transverse) for x in (start, end))
                for p in (neighbour, diagonal)
            ]
            for i, q in enumerate(edge_integrals(start, end, lines, min)):
                derivatives[i] += length * q

    moments = tuple(scale(normal, v) for v in values)
    rates = tuple(add(scale(normal, dv), scale(normal_rate, v)) for v, dv in zip(values, derivatives))
    flow = tuple(offset[normal_axis] * integrand_rate(m) for m in MONOMIALS[:4])
    return moments, rates, flow


def born_face(offset, planes, low, high):
    """First-order strip measure on the line where four bisectors meet."""
    a, b = (k for k in AXES if offset[k])
    free = next(k for k in AXES if not offset[k])
    face = planes[offset]
    distance = face[2]
    # e_free x transverse == distance. Using this transverse parameter
    # keeps the oriented strip integral rational without a square root.
    transverse = (
        (Q(0), distance[2], -distance[1]),
        (-distance[2], Q(0), distance[0]),
        (distance[1], -distance[0], Q(0)),
    )[free]
    peers = [planes[axis(k, offset[k])] for k in (a, b)]
    lower, upper = sorted(peers, key=lambda p: dot(p[2], transverse))
    require(dot(lower[2], transverse) < 0 < dot(upper[2], transverse), "strip is bounded on both sides")
    start, end = face_edge(scale(distance, Q(1, 2)), low, high, free)
    width = []
    for x in (start, end):
        velocity = normal_plane_velocity(face, x)
        width.append(edge_bound(upper, x, velocity, transverse) - edge_bound(lower, x, velocity, transverse))
    integrated = edge_integrals(start, end, [tuple(width), (Q(0), Q(0))], max)
    length = high[free] - low[free]
    return tuple(scale(distance, length * value) for value in integrated)


def translated(moments, rates, offset, velocity):
    """Translate oriented moments and their derivatives into a moving chart."""
    shift_values, shift_rates = [], []
    for m in MONOMIALS:
        value, rate = ZERO, ZERO
        for mask in product((False, True), repeat=len(m)):
            keep = tuple(k for k, use in zip(m, mask) if use)
            shift = tuple(k for k, use in zip(m, mask) if not use)
            base = MONOMIAL_INDEX[keep]
            weight = math.prod(offset[k] for k in shift)
            dw = sum(velocity[k] * math.prod(offset[l] for j, l in enumerate(shift) if j != i)
                     for i, k in enumerate(shift))
            value = add(value, scale(moments[base], weight))
            rate = add(rate, add(scale(rates[base], weight), scale(moments[base], dw)))
        shift_values.append(value)
        shift_rates.append(rate)
    return tuple(shift_values), tuple(shift_rates)


def divergence_identity(surface, volume_moments):
    for outward, sources in zip(surface, MONOMIALS):
        for k in AXES:
            expected = Q(0)
            for i, axis_index in enumerate(sources):
                if axis_index == k:
                    remainder = sources[:i] + sources[i + 1:]
                    expected += volume_moments[MONOMIAL_INDEX[remainder]]
            require(outward[k] == expected, "exact local oriented surface moment identity")


def catalogue_departure(catalog, sign):
    require(sign in (-1, 1), "explicit one-sided departure direction")
    primary, opposite = {}, {}
    volumes = {}
    for index, owner in sorted(catalog.cells.items()):
        planes = {offset: catalog.neighbour(index, offset, sign) for offset in OFFSETS}
        low = tuple(planes[axis(k, -1)][2][k] / 2 for k in AXES)
        high = tuple(planes[axis(k, 1)][2][k] / 2 for k in AXES)
        volume = math.prod(hi - lo for lo, hi in zip(low, high))
        sums, tangent = list(ZERO_MOMENTS), list(ZERO_MOMENTS)
        volume_rate = [Q(0)] * 4
        for offset, (peer, image, distance, velocity) in planes.items():
            rank = sum(bool(x) for x in offset)
            if rank == 1:
                moments, derivative, flow = positive_face(offset, planes, low, high)
                volume_rate = [x + y for x, y in zip(volume_rate, flow)]
            elif rank == 2:
                moments = ZERO_MOMENTS
                derivative = born_face(offset, planes, low, high)
            else:
                moments = derivative = ZERO_MOMENTS
            sums = [add(x, y) for x, y in zip(sums, moments)]
            tangent = [add(x, y) for x, y in zip(tangent, derivative)]
            forward = owner.id < peer or (owner.id == peer and next(n for n in image if n) > 0)
            if forward:
                key = (owner.id, peer, *image)
                require(key not in primary, "unique canonical contact")
                primary[key] = (rank, moments, derivative)
            else:
                key = (peer, owner.id, *(-n for n in image))
                require(key not in opposite, "unique opposite incidence")
                mv, dv = translated(moments, derivative, scale(distance, -1), scale(velocity, -1))
                opposite[key] = (rank, tuple(scale(v, -1) for v in mv), tuple(scale(v, -1) for v in dv))
        static = [volume, *(volume * (lo + hi) / 2 for lo, hi in zip(low, high))]
        divergence_identity(sums, static)
        divergence_identity(tangent, volume_rate)
        volumes[owner.id] = (static, volume_rate)
    require(primary == opposite, "both incidences in the same moving periodic chart")
    require(sum(v[0][0] for v in volumes.values()) == math.prod(catalog.width), "periodic volume")
    require(sum(v[1][0] for v in volumes.values()) == 0, "exact global volume-rate closure")
    return primary, volumes


def packet(body):
    catalog = Catalog.from_bytes(body)
    sides = {}
    for label, sign in (("future", 1), ("past", -1)):
        contacts, volumes = catalogue_departure(catalog, sign)
        present = [(key, row) for key, row in sorted(contacts.items()) if row[0] == 1 or any(row[2][0])]
        sides[label] = dict(
            direction=sign,
            positive_faces=sum(row[0] == 1 for row in contacts.values()),
            line_contacts=sum(row[0] == 2 for row in contacts.values()),
            point_contacts=sum(row[0] == 3 for row in contacts.values()),
            born_linear_faces=sum(row[0] == 2 and any(row[2][0]) for row in contacts.values()),
            cells={owner: [[str(x) for x in v] for v in value] for owner, value in sorted(volumes.items())},
            faces=[dict(key=key, contact_dimension=3-row[0], moments=[[str(x) for x in v] for v in row[1]],
                        directional_rates=[[str(x) for x in v] for v in row[2]]) for key, row in present],
        )
    return dict(schema=SCHEMA, catalog_sha256=hashlib.sha256(body).hexdigest(),
                monomials=MONOMIALS, volume_monomials=MONOMIALS[:4],
                axis_sizes=list(map(len, catalog.axes)), owner_count=len(catalog.cells), sides=sides)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("output", type=Path)
    options = parser.parse_args()
    result = packet(options.catalog.read_bytes())
    with options.output.open("xb") as stream:
        stream.write(gzip.compress((json.dumps(result, sort_keys=True, separators=(",", ":"))+"\n").encode(),mtime=0))
