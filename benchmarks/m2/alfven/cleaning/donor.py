"""Reconstruct B01 centroid motion and both linear donor stages from native polygons."""
from dataclasses import dataclass
import math

import numpy as np

from advective import auxiliary, error
from replay import require
from scalar import images, POTENTIAL


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def accumulate(owner, data, count):
    if data.ndim == 1:
        return np.bincount(owner, weights=data, minlength=count)
    return np.column_stack([np.bincount(owner, weights=row, minlength=count) for row in data.T])


@dataclass
class Faces:
    owner: np.ndarray
    peer: np.ndarray
    arm: np.ndarray
    other_arm: np.ndarray
    resolved: np.ndarray
    velocity: np.ndarray
    coefficients: np.ndarray
    recovered: int


def coefficients(owner, arm, area, volume):
    """Return each sample's three gradient coefficients via batched SVD."""
    n = len(volume)
    counts = np.bincount(owner, minlength=n)
    require(min(counts) > 4 and max(counts) <= 256, "incident face counts")
    order = np.argsort(owner, kind="stable")
    slot = np.empty_like(order)
    slot[order] = np.arange(len(order)) - np.repeat(np.cumsum(counts)-counts, counts)
    design = np.zeros((n, max(counts), 4))
    h = np.cbrt(volume)
    weights = np.sqrt(area)
    design[owner, slot, 0] = weights
    design[owner, slot, 1:] = arm*(weights/h[owner])[:, None]
    u, s, vt = np.linalg.svd(design, full_matrices=False)
    require(np.isfinite(s).all() and np.all(s[:, -1] > 1.e-13*s[:, 0]), "rank of linear face fit")
    transposed = (u / s[:, None, :]) @ vt
    return transposed[owner, slot, 1:] * (weights/h[owner])[:, None]


@dataclass
class Surface:
    face: np.ndarray
    v0: np.ndarray
    v1: np.ndarray
    v2: np.ndarray
    tri: np.ndarray
    area: np.ndarray
    centroid: np.ndarray
    recovered: int


def surface(position, left, right, image, counts, vertices, turns):
    m = len(left)
    require(np.all(counts >= 3) and counts.sum() == len(vertices) and np.isfinite(vertices).all(),
            "positive polygon inventory")
    face = np.repeat(np.arange(m), counts)
    center = accumulate(face, vertices, m) / counts[:, None]
    v0 = center[face]
    v1 = vertices
    following = np.arange(len(vertices)) + 1
    following[np.cumsum(counts)-1] -= counts
    v2 = vertices[following]
    tri = .5*np.linalg.norm(np.cross(v1-v0, v2-v0), axis=1)
    area = accumulate(face, tri, m)
    # A rounded center can also give spurious area to a collapsed
    # polygon. Check an anchored fan independently of the center.
    a = vertices - vertices[(np.cumsum(counts)-counts)[face]]
    anchored = accumulate(face, np.linalg.norm(np.cross(a, a[following]), axis=1), m)
    missing = np.flatnonzero((area == 0) | (anchored == 0))
    if len(missing):
        require(turns is not None, "lost positive-area polygon")
        from certified_fans import certified_fans
        for span, weights in certified_fans(position, turns, left, right, image, counts, vertices, missing):
            tri[span] = weights
        area = accumulate(face, tri, m)
    require(np.all(area > 0) and np.isfinite(area).all(), "lost positive-area polygon")
    centroid = accumulate(face, tri[:, None]*(v0+v1+v2), m)/(3.*area[:, None])
    return Surface(face, v0, v1, v2, tri, area, centroid, len(missing))


def motion(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns=None):
    """Integrate affine bisector speed times the moment arm using triangle edge midpoints."""
    n, m = len(volume), len(left)
    require(np.all(volume > 0)
            and all(np.isfinite(x).all() for x in (position, offset, volume, generator, boost)),
            "finite mesh and stage gas volumes")
    d = position[right] - position[left] + image
    length = np.linalg.norm(d, axis=1)
    require(np.all(length > 0), "coincident bisector generators")
    fan = surface(position, left, right, image, counts, vertices, turns)
    face, tri, area, centroid = fan.face, fan.tri, fan.area, fan.centroid
    v0, v1, v2 = fan.v0, fan.v1, fan.v2
    relative = generator[left] - generator[right]
    constant = dot(d, generator[right])
    volume_flux = np.zeros(m)
    moment_flux = np.zeros((m, 3))
    for r in (.5*(v0+v1), .5*(v1+v2), .5*(v2+v0)):
        speed = (constant[face] + dot(r, relative[face])) / length[face]
        flux = tri*speed/3.
        volume_flux += accumulate(face, flux, m)
        moment_flux += accumulate(face, r*flux[:, None], m)
    ml = moment_flux - offset[left]*volume_flux[:, None]
    mr = (offset[right]+d)*volume_flux[:, None] - moment_flux
    velocity = boost + (accumulate(left, ml, n)+accumulate(right, mr, n))/volume[:, None]
    require(np.isfinite(velocity).all(), "centroid motion")
    owner, peer = np.r_[left, right], np.r_[right, left]
    a, b = centroid-offset[left], centroid-d-offset[right]
    arm, other = np.vstack((a, b)), np.vstack((b, a))
    weight = np.tile(area, 2)
    resolved = weight > 64.*np.finfo(float).eps*np.cbrt(np.minimum(volume[owner], volume[peer]))**2
    return Faces(owner, peer, arm, other, resolved, velocity, coefficients(owner, arm, weight, volume),
                 fan.recovered)


def slopes(points, volume, potential):
    result = np.empty((len(points), 3, 3))
    for i, size in enumerate(np.cbrt(volume)):
        ids, delta, w = images(points, i, 4.*size)
        x, y, z = (delta/size).T
        basis = np.column_stack((np.ones_like(x), x, y, z, x*x, x*y, x*z, y*y, y*z, z*z))
        fit, _, rank, _ = np.linalg.lstsq(
            w[:, None]*basis, w[:, None]*(potential[ids]-potential[i]), rcond=None)
        require(rank == 10, "rank of potential fit")
        result[i] = fit[1:4].T/size
    return result


def limiter(faces, a, g):
    keep = faces.resolved
    i, j = faces.owner[keep], faces.peer[keep]
    jump = a[j]-a[i]
    chord = (faces.arm-faces.other_arm)[keep]
    l = jump - dot(g[i], chord[:, None])
    r = dot(g[j], chord[:, None]) - jump

    def maximum(values):
        out = np.zeros_like(a)
        np.maximum.at(out, i, values)
        return out

    upper = maximum(jump) + maximum(np.minimum(-l, -r))
    lower = -maximum(-jump) - maximum(np.minimum(l, r))
    extrapolation = dot(g[i], faces.arm[keep, None])
    ratio = np.ones_like(extrapolation)
    np.divide(np.where(extrapolation > 0, upper[i], lower[i]), extrapolation,
              out=ratio, where=extrapolation != 0)
    scale = np.ones_like(a)
    np.minimum.at(scale, i, ratio)
    return g*scale[:, :, None]


def rate(faces, a, gradient, relative, reverse=False):
    i, j = faces.owner, faces.peer
    choose_self = (dot(relative[i], faces.arm) < 0) ^ reverse
    donor = np.where(choose_self, i, j)
    arm = np.where(choose_self[:, None], faces.arm, faces.other_arm)
    trace = a[donor]-a[i] + dot(gradient[donor], arm[:, None])
    influence = dot(relative[i], faces.coefficients)
    return accumulate(i, trace*influence[:, None], len(a))


def check_stage(points, volume, state, origin, faces, generator, target):
    u, _ = auxiliary(points, volume, state, origin)
    a = state[:, POTENTIAL]
    raw = slopes(points, volume, a)
    limited = limiter(faces, a, raw)
    velocity = faces.velocity-u
    observed = rate(faces, a, limited, velocity)
    return dict(transport=error(observed-target, "linear transport"),
                reverse=error(rate(faces, a, limited, velocity, True)-target, "reversal", math.inf),
                unlimited=error(rate(faces, a, raw, velocity)-target, "no limiter", math.inf),
                generator=error(rate(faces, a, limited, generator-u)-target, "site motion", math.inf),
                near_ties=int(np.count_nonzero(np.abs(dot(velocity[faces.owner], faces.arm)) < 1.e-13)),
                incidences=len(faces.owner), recovered=faces.recovered,
                unresolved=int(np.count_nonzero(~faces.resolved)))
