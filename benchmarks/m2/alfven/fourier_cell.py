"""Enclose a Fourier volume average on an oriented convex rational polyhedron."""

from dataclasses import dataclass
from fractions import Fraction as F
from functools import lru_cache
from math import factorial

BITS = 128
UNIT = 1 << BITS


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def minus(left, right):
    return tuple(a - b for a, b in zip(left, right))


def cross(a, b):
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def outward_ratio(numerator, denominator, upper):
    """Round an integer ratio with a positive denominator to the enclosing grid."""
    scaled = numerator << BITS
    whole = -(-scaled // denominator) if upper else scaled // denominator
    return F(whole, UNIT)


def outward(value, upper):
    return outward_ratio(value.numerator, value.denominator, upper)


def arctangent_reciprocal(den):
    """Alternating Taylor enclosure of atan(1/den) for den > 1."""
    if not isinstance(den, int) or den <= 1:
        raise ValueError("arctangent requires an integer denominator greater than one")
    term = F(1, den)
    total = term
    k = 1
    while True:
        term *= F(-(2 * k - 1), (2 * k + 1) * den * den)
        if abs(term) < F(1, UNIT * 256):
            return tuple(sorted((total, total + term)))
        total += term
        k += 1


@lru_cache(maxsize=1)
def tau_interval():
    a, b = arctangent_reciprocal(5)
    c, d = arctangent_reciprocal(239)
    return outward(32 * a - 8 * d, False), outward(32 * b - 8 * c, True)


@dataclass(frozen=True)
class Average:
    cosine: tuple
    sine: tuple
    volume: F


def simplex_average(turns):
    """Mean exp(2πi·turn) on a tetrahedron, including repeated vertex phases."""
    if len(turns) != 4:
        raise ValueError("four tetrahedral phases required")
    turns = tuple(map(F, turns))
    whole_turns = ((max(turns) + min(turns) + 1) / 2) // 1
    turns = tuple(t - whole_turns for t in turns)
    tau_lo, tau_hi = tau_interval()
    tau = (tau_lo + tau_hi) / 2
    u = [tau * t for t in turns]
    radius = max(abs(v) for v in u)
    # C02 in a unit cell has at most six turns across it. Reject unwrapped
    # charts beyond that domain rather than silently delivering a loose bound.
    if max(turns) - min(turns) > 6:
        raise ValueError("cell phase span exceeds the declared unit-box bound")
    order = 0
    remainder = radius
    while remainder > F(1, 1 << 96):
        order += 1
        remainder *= radius / (order + 1)
    # For uniform barycentric coordinates, E[(Σ λ_j u_j)^m]/m!
    # equals 6 h_m(u_0,...,u_3)/(m+3)!, even when vertex phases coincide.
    homogeneous = [F(1)] + [F(0)] * order
    for value in u:
        for m in range(1, order + 1):
            homogeneous[m] += value * homogeneous[m - 1]
    real = imag = F(0)
    for m, hm in enumerate(homogeneous):
        term = 6 * hm / factorial(m + 3)
        if m % 4 >= 2:
            term = -term
        if m % 2:
            imag += term
        else:
            real += term
    # The real-axis complex exponential and its first derivative have norm 1.
    error = remainder + max(abs(t) for t in turns) * (tau_hi - tau_lo) / 2

    def bounds(v):
        return outward(v - error, False), outward(v + error, True)

    return bounds(real), bounds(imag)


def cell_average(vertices, faces, wavevector, phase_turns=0):
    """Use exact vertices and outward planar face cycles in one unwrapped chart."""
    vertices = [tuple(F(x) for x in v) for v in vertices]
    if (
        len(vertices) < 4
        or len(wavevector) != 3
        or any(type(v) is not int for v in wavevector)
        or any(len(v) != 3 for v in vertices)
        or len(set(vertices)) != len(vertices)
    ):
        raise ValueError("distinct three-dimensional cell vertices required")
    center = tuple(sum(v[j] for v in vertices) / len(vertices) for j in range(3))
    local = [minus(v, center) for v in vertices]
    phase = [dot(wavevector, v) + F(phase_turns) for v in vertices]
    base = dot(wavevector, center) + F(phase_turns)
    edges = set()
    used = set()
    simplices = []
    for face in faces:
        face = tuple(face)
        if (
            len(face) < 3
            or len(set(face)) != len(face)
            or any(type(i) is not int or not 0 <= i < len(vertices) for i in face)
        ):
            raise ValueError("invalid polygon vertex indices")
        used.update(face)
        a = face[0]
        normal = None
        for j in range(1, len(face) - 1):
            b, c = face[j : j + 2]
            n = cross(minus(vertices[b], vertices[a]), minus(vertices[c], vertices[a]))
            six_volume = dot(n, local[a])
            if six_volume < 0 or (not six_volume and any(n)):
                raise ValueError("inward or nonconvex face fan")
            if six_volume:
                normal = n
                simplices.append((six_volume / 6, (base, phase[a], phase[b], phase[c])))
        if normal is None:
            raise ValueError("zero-area polygon")
        signed = [dot(normal, minus(v, vertices[a])) for v in vertices]
        if any(signed[j] != 0 for j in face) or max(signed) > 0:
            raise ValueError("face is not a planar convex supporting boundary")
        # A valid face is an outward traversal of its convex polygon. This
        # also rejects a self-intersecting cycle or a disconnected face fan.
        for u, v in zip(face, face[1:] + face[:1]):
            edge = minus(vertices[v], vertices[u])
            if any(
                dot(normal, cross(edge, minus(vertices[j], vertices[u]))) < 0
                for j in face
            ):
                raise ValueError("nonconvex or crossing polygon cycle")
            if (u, v) in edges:
                raise ValueError("duplicate directed boundary edge")
            edges.add((u, v))
    if (
        used != set(range(len(vertices)))
        or not edges
        or any((v, u) not in edges for u, v in edges)
    ):
        raise ValueError("open or incomplete polyhedron boundary")
    volume = sum(v for v, _ in simplices)
    acc = [F(0)] * 4
    for v, values in simplices:
        re, im = simplex_average(values)
        for i, z in enumerate(re + im):
            acc[i] += v * z
    out = [outward(q / volume, bool(i % 2)) for i, q in enumerate(acc)]
    return Average(tuple(out[:2]), tuple(out[2:]), volume)
