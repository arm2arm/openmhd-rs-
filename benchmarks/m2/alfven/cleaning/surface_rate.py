"""Surface transport of moments about the instantaneous face centroid."""
from dataclasses import dataclass

import numpy as np

from donor import accumulate, dot, surface
from face_fan import times
from replay import require
from screen import covariance, I, J, products


EDGE = 2.e-13


def symmetric(a, b):
    return a[:, I]*b[:, J]+a[:, J]*b[:, I]


def boundary(fan, left, right, normals, distance, velocity, speed_gradient):
    """Match both endpoints of each oriented edge to another active bisector."""
    own, peer = np.r_[left, right], np.r_[right, left]
    counts = np.bincount(own, minlength=len(velocity))
    require(min(counts) >= 4 and max(counts) <= 256, "incident plane count")
    table = np.full((len(counts), max(counts)), -1, dtype=int)
    order = np.argsort(own, kind="stable")
    slot = np.arange(len(own))-np.repeat(np.cumsum(counts)-counts, counts)
    table[own[order], slot] = order
    face = fan.face
    start, stop = fan.v1, fan.v2
    normal = normals[face]
    index = table[left[face]]
    all_normals = np.vstack((normals, -normals))
    other = all_normals[index]
    half = .5*np.tile(distance, 2)[index]
    miss = np.maximum(abs(dot(start[:, None], other)-half), abs(dot(stop[:, None], other)-half))
    cosine = dot(normal[:, None], other)
    sine = np.linalg.norm(np.cross(normal[:, None], other), axis=2)
    length = np.linalg.norm(stop-start, axis=1)
    outward = np.cross(stop-start, normal)
    ok = (index >= 0) & (index != face[:, None]) & (sine > 1.e-12) & (miss <= EDGE)
    require(ok.any(axis=1).all(), "edge without an adjacent active bisector")
    # Prefer the supporting plane whose tangential projection points out of
    # this face. Coincident rounded vertices may have several candidates.
    score = dot(outward[:, None], other)/np.maximum(sine, 1.e-12)
    slot = np.argmax(np.where(ok, score, -np.inf), axis=1)
    rows = np.arange(len(face)), slot
    chosen = index[rows]
    gradient = np.vstack((speed_gradient, -speed_gradient))
    m, c, s = other[rows], cosine[rows], sine[rows]
    one = dot(velocity[right[face]], normal)
    two = dot(velocity[peer[chosen]], m)
    area_rate = np.zeros(len(left))
    first = np.zeros((len(left), 3))
    second = np.zeros((len(left), 6))
    for p, weight in ((start, 1.), (.5*(start+stop), 4.), (stop, 1.)):
        speed = one+dot(p, speed_gradient[face])
        extra = two+dot(p, gradient[chosen])
        factor = weight/6.*length*(extra-c*speed)/s
        arm = p-fan.centroid[face]
        area_rate += accumulate(face, factor, len(left))
        first += accumulate(face, times(factor, arm), len(left))
        second += accumulate(face, times(factor, products(arm)), len(left))
    report = dict(edges=len(face), zero_edges=int(np.count_nonzero(length == 0)),
                  multiple=int(np.count_nonzero(ok.sum(axis=1) > 1)), miss=float(miss[rows].max()))
    return area_rate, first, second, report


@dataclass
class Motion:
    left: np.ndarray
    right: np.ndarray
    normal: np.ndarray
    normal_rate: np.ndarray
    basis: np.ndarray
    basis_rate: np.ndarray
    velocity: np.ndarray
    volume: np.ndarray
    dilation: np.ndarray
    report: dict

    def divergence(self, face_values):
        n = len(self.volume)
        return (accumulate(self.left, face_values, n)-accumulate(self.right, face_values, n))/self.volume[:, None]


def motion(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns=None):
    """All velocities are in the chart translating with the uniform boost."""
    fan = surface(position, left, right, image, counts, vertices, turns)
    area = fan.area
    cov = covariance(fan)
    d = position[right]-position[left]+image
    length = np.linalg.norm(d, axis=1)
    require(np.all(length > 0) and np.all(volume > 0), "positive moving geometry")
    normal = d/length[:, None]
    slope = (generator[left]-generator[right])/length[:, None]
    dn = times(dot(slope, normal), normal)-slope
    speed = dot(generator[right], normal)+dot(fan.centroid, slope)
    da, dm, dq, report = boundary(fan, left, right, normal, length, generator, slope)
    matrix = np.empty((len(area), 3, 3))
    matrix[:, I, J] = matrix[:, J, I] = cov
    skew = np.einsum("fij,fj->fi", matrix, slope)
    flux = area*speed
    dm += times(flux, normal)
    dq += times(area, symmetric(normal, skew))
    a, b = fan.centroid-offset[left], fan.centroid-d-offset[right]
    n = len(volume)
    dilation = (accumulate(left, flux, n)-accumulate(right, flux, n))/volume
    first = times(area, skew)
    velocity = (accumulate(left, first+times(flux, a), n)
                - accumulate(right, first+times(flux, b), n))/volume[:, None]

    def basis(i, r):
        scale = np.cbrt(volume[i])
        value = times(area, np.column_stack((np.ones(len(r)), r/scale[:, None],
                                             (products(r)+cov)/scale[:, None]**2)))
        moment = dm-times(area, velocity[i])
        linear = moment+times(da, r)
        quadratic = dq+symmetric(r, moment)+times(da, products(r))
        rate = np.column_stack((da, linear/scale[:, None], quadratic/scale[:, None]**2))
        return value, rate

    pairs = [basis(left, a), basis(right, b)]
    value, rate = [np.vstack(columns) for columns in zip(*pairs)]
    require(all(np.isfinite(v).all() for v in (value, rate, velocity, dilation, dn)), "surface rates")
    return Motion(left, right, normal, dn, value, rate, velocity, volume, dilation, report)
