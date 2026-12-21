"""Mesh packets and an independent plane-wave volume and Fourier calculation."""

from fractions import Fraction
import math
import struct
import numpy as np

from m2b_periodic_geometry import cartesian, irregular_with_ridges
from m2c_localized_refinement import third_polygon_moments
from m2c_reduce_localized_refinement import require
from m2c_shared_face_spatial import ordered_polygons, polygon_moments, positions
from oblique_wave import AMPLITUDE, E1, E2, K, LENGTH


def polygons(n, family):
    points = positions(n, family)
    if family == "regular":
        mesh = cartesian(n, points)
        groups = []
        for axis in range(3):
            idx = np.arange(axis*n**3, (axis+1)*n**3)
            corners = np.zeros((4, 3))
            corners[:, (axis+1) % 3] = [-1., 1., 1., -1.]
            corners[:, (axis+2) % 3] = [-1., -1., 1., 1.]
            d = np.broadcast_to(corners[None, :, :] / (2*n), (len(idx), 4, 3))
            groups.append((idx, d, np.roll(d, -1, axis=1)))
    else:
        mesh, vertices, faces = irregular_with_ridges(n, points)
        groups = ordered_polygons(mesh, vertices, faces)
    return mesh, list(polygon_moments(mesh, groups))


def extensions(mesh, groups):
    faces = len(mesh["area"])
    rings = [None] * faces
    cov = np.empty((faces, 3, 3))
    third = np.empty((faces, 10))
    for ix, d, e, area, covariance in groups:
        cov[ix] = covariance
        third[ix] = third_polygon_moments(d, e, area, mesh["normal"][ix])
        for j, offsets in zip(ix, d):
            require(rings[j] is None, "duplicate polygon")
            rings[j] = struct.pack("<Q", len(offsets)) + offsets.astype("<f8").tobytes()
    require(all(rings), "missing polygon")
    return cov, b"M2CSPL01" + b"".join(rings), b"M2CCUB01" + third.astype("<f8").tobytes()


def plane_tetra(phase):
    """Mean of exp(i phase) over a tetrahedron from simplex moments."""
    mid = phase.mean(axis=-1)
    x = phase - mid[..., None]
    a, b, c, d = np.moveaxis(x, -1, 0)
    sums = (a+b+c+d, a*b+a*c+a*d+b*c+b*d+c*d, a*b*(c+d)+c*d*(a+b), a*b*c*d)
    history = [np.ones_like(a), 0., 0., 0.]
    value = np.ones_like(mid, dtype=complex)
    for k in range(1, 27):
        h = sum((-1)**j * e * prev for j, (e, prev) in enumerate(zip(sums, history)))
        history = [h] + history[:3]
        value += (1j**k * 6 / math.factorial(k+3)) * h
    radius = float(abs(x).max())
    return value * np.exp(1j*mid), radius**27 / math.factorial(27)


def phasor(mesh, groups):
    wave = math.tau*np.array(K)
    vol = np.zeros_like(mesh["vol"])
    integral = np.zeros(len(vol), dtype=complex)
    bound = 0.
    for ix, d, e, area, _ in groups:
        center = mesh["face"][ix]
        fv = center @ wave
        for side, shift, sign in (("left", 0., 1.), ("right", mesh["image"][ix], -1.)):
            owners = mesh[side][ix]
            origin = mesh["generators"][owners] + shift
            height = sign*np.einsum("ni,ni->n", center-origin, mesh["normal"][ix])
            require((height > 0).all(), "positive tetrahedron")
            v = area * height[:, None] / 3.
            base = np.broadcast_to(fv[:, None], area.shape)
            q, err = plane_tetra(np.stack((np.broadcast_to((origin @ wave)[:, None], area.shape),
                                           base, base + d @ wave, base + e @ wave), axis=-1))
            np.add.at(vol, owners, v.sum(axis=1))
            np.add.at(integral, owners, (v*q).sum(axis=1))
            bound = max(bound, err)
    require(abs(vol/mesh["vol"] - 1.).max() < 1e-10, "volume replay")
    return integral / vol, bound + 2e-12


def transverse(z):
    return AMPLITUDE*(z.imag[:, None]*E1 + z.real[:, None]*E2)


def wave_data(mesh, groups):
    z = np.exp(1j * math.tau * (mesh["cell"] @ K))
    target, err = phasor(mesh, groups)
    return transverse(z)/(math.tau*LENGTH), transverse(target), err*AMPLITUDE


def truncated(x, primitive=False):
    """Centred quintic value or integral from minus infinity as exact fractions."""
    degree = 6 if primitive else 5
    value = sum((-1)**j * math.comb(6, j) * max(Fraction(x)+3-j, 0)**degree
                for j in range(7))
    return Fraction(value, math.factorial(degree))


def cube_prediction(mesh, n):
    """Apply the exact cardinal interpolation symbol, independently of Rust."""
    half = Fraction(1, 2)
    offsets = np.arange(-3, 4)
    t = math.tau*np.array(K)/n
    phase = np.exp(1j*offsets[:, None]*t)
    kernel = np.array([float(truncated(i)) for i in range(-3, 4)])
    face = np.array([float(truncated(half-i)) for i in range(-3, 4)])
    average = np.array([float(truncated(half-i, True)-truncated(-half-i, True)) for i in range(-3, 4)])
    denominator = kernel @ phase
    p = (face @ phase) * np.exp(-.5j*t) / denominator
    s = (average @ phase) / denominator
    derivative = 2*n*np.sin(t/2)*p*np.roll(s, 1)*np.roll(s, 2)
    require(abs(derivative.imag).max() < 1e-12, "phase symmetry")
    z = np.exp(1j*math.tau*(mesh["cell"] @ K))
    return np.cross(derivative.real, transverse(1j*z))/(math.tau*LENGTH)
