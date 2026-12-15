"""Audit the two induction sources from the original moving periodic cells."""
from dataclasses import dataclass
import math

import numpy as np

from advective import GUIDE, auxiliary, error
from donor import accumulate, coefficients, dot, surface
from face_fan import solve, times
from replay import require
from scalar import FIELD, GAMMA

EMF = 2.e-12
TARGET = 2.e-11


@dataclass
class Mesh:
    left: np.ndarray
    right: np.ndarray
    normal: np.ndarray
    velocity: np.ndarray
    area: np.ndarray
    volume_rate: np.ndarray
    owner: np.ndarray
    peer: np.ndarray
    arm: np.ndarray
    gradient: np.ndarray
    resolved: np.ndarray

    def mean(self, data):
        n = len(self.volume_rate)
        return (accumulate(self.left, times(self.area, data), n)
                + accumulate(self.right, times(self.area, data), n)) / np.bincount(
                    self.owner, weights=np.tile(self.area, 2), minlength=n)[:, None]


def mesh(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns=None):
    fan = surface(position, left, right, image, counts, vertices, turns)
    d = position[right]-position[left]+image
    length = np.linalg.norm(d, axis=1)
    require(np.all(length > 0) and np.all(volume > 0), "positive flux geometry")
    normal = d/length[:, None]
    mean = .5*(generator[left]+generator[right])
    speed = dot(fan.centroid-d*.5, generator[left]-generator[right])/length
    deformation = mean+times(speed, normal)
    volume_flux = fan.area*dot(deformation, normal)
    n = len(volume)
    change = accumulate(left, volume_flux, n)-accumulate(right, volume_flux, n)
    owner, peer = np.r_[left, right], np.r_[right, left]
    arm = np.vstack((fan.centroid-offset[left], fan.centroid-d-offset[right]))
    chord = arm[:len(left)]-arm[len(left):]
    gradient = coefficients(owner, np.vstack((chord, -chord)), np.tile(fan.area, 2), volume)
    resolved = fan.area > 64.*np.finfo(float).eps*np.cbrt(np.minimum(volume[left], volume[right]))**2
    return Mesh(left, right, normal, deformation+boost, fan.area, change, owner, peer, arm, gradient, resolved)


def traces(faces, volume, state):
    density = state[:, 0]/volume
    velocity = state[:, 1:4]/state[:, :1]
    field = state[:, FIELD]
    pressure = (GAMMA-1.)*(state[:, 4]/volume-.5*(density*dot(velocity, velocity)+dot(field, field)))
    q = np.column_stack((density, velocity, pressure, field))
    require(np.isfinite(q).all() and np.all(density > 0.) and np.all(pressure > 0.), "gas primitives")
    owner, peer = faces.owner, faces.peer
    jump = q[peer]-q[owner]
    slopes = np.stack([accumulate(owner, times(c, jump), len(q)) for c in faces.gradient.T], axis=2)
    keep = np.tile(faces.resolved, 2)
    ids = owner[keep]
    low, high = np.zeros_like(q), np.zeros_like(q)
    np.minimum.at(low, ids, jump[keep])
    np.maximum.at(high, ids, jump[keep])
    change = dot(slopes[ids], faces.arm[keep, None])
    ratio = np.ones_like(change)
    np.divide(np.where(change > 0., high[ids], low[ids]), change, out=ratio, where=change != 0.)
    scale = np.ones_like(q)
    np.minimum.at(scale, ids, ratio)
    result = q[owner]
    result[keep] += change*scale[ids]
    a, b = pressure[ids], pressure[peer[keep]]
    sensor = np.ones_like(pressure)
    np.minimum.at(sensor, ids, np.minimum(a, b)/np.maximum(a, b))
    omega = np.minimum(sensor[faces.left], sensor[faces.right])**3
    return *np.split(result, 2), omega


def components(faces, volume, state, auxiliary_velocity, reference):
    """Compute physical terms before reading either recorded rate."""
    left, right, omega = traces(faces, volume, state)
    flux = solve(left, right, faces.normal, faces.velocity, omega)
    normal = faces.mean(flux.normal_emf)
    auxiliary_term = np.cross(auxiliary_velocity, faces.mean(flux.magnetic))
    tangential = faces.mean(flux.tangential_emf)
    emf = tangential+normal-auxiliary_term
    weighted = times(faces.area, flux.induction+np.outer(dot(faces.normal, flux.magnetic), reference))
    net = accumulate(faces.right, weighted, len(volume))-accumulate(faces.left, weighted, len(volume))
    changing = times(faces.volume_rate, state[:, FIELD])
    value = (net-changing)/volume[:, None]
    return emf, value, net, normal, auxiliary_term, flux


def audit(faces, volume, state, auxiliary_velocity, reference, observed, target):
    emf, value, net, normal, auxiliary_term, flux = components(faces, volume, state, auxiliary_velocity, reference)
    return dict(emf=error(emf-observed, "electromotive", EMF),
                target=error(value-target, "physical induction", TARGET),
                conservation=error(net.sum(axis=0), "induction conservation", EMF),
                omit_normal=error(emf-normal-observed, "normal", math.inf),
                omit_auxiliary=error(emf+auxiliary_term-observed, "auxiliary", math.inf),
                pure_hll=error(faces.mean(flux.hll_emf)+normal-auxiliary_term-observed, "HLL", math.inf),
                fixed_volume=error(net/volume[:, None]-target, "fixed volume", math.inf),
                faces=len(faces.area), unresolved=int(np.count_nonzero(~faces.resolved)))


def stage(faces, volume, points, state, origin, observed, source, label, boost):
    u, _ = auxiliary(points, volume, state, origin)
    reference = boost+(GUIDE if label.startswith("standing-") else 0.)
    return audit(faces, volume, state, u, reference, observed[:, 18:21], source[:, :3])
