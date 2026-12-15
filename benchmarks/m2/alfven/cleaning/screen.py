"""Independently assemble the periodic quadratic curl and audit the screened equation."""
from dataclasses import dataclass
import math

import numpy as np

from advective import GUIDE, error
from donor import accumulate, surface
from replay import require
from scalar import FIELD, POTENTIAL, images
from screen_limits import ABSOLUTE, FLOOR, NORMAL


I, J = (0, 0, 0, 1, 1, 2), (0, 1, 2, 1, 2, 2)


def products(p):
    return p[:, I]*p[:, J]


def covariance(fan):
    """Integrate the six centered moments using the three edge midpoints."""
    a, b, c = fan.v0, fan.v1, fan.v2
    center = fan.centroid[fan.face]
    tensor = sum(products(.5*(p+q)-center) for p, q in ((a, b), (a, c), (b, c)))
    return accumulate(fan.face, fan.tri[:, None]*tensor, len(fan.area))/(3.*fan.area[:, None])


@dataclass
class Curl:
    # g[k, i, j] is the weight of input j on direction k in cell i.
    g: np.ndarray
    volume: np.ndarray

    def apply(self, values):
        x, y, z = self.g @ values
        return np.column_stack((y[:, 2]-z[:, 1], z[:, 0]-x[:, 2], x[:, 1]-y[:, 0]))

    def dual(self, values):
        x, y, z = self.g.transpose(0, 2, 1) @ (self.volume[:, None]*values)
        return np.column_stack((z[:, 1]-y[:, 2], x[:, 2]-z[:, 0], y[:, 0]-x[:, 1]))

    def diagonal(self):
        # Sum the two transverse squared coefficients for each component.
        sums = np.einsum("kij,kij,i->jk", self.g, self.g, self.volume)
        return sums[:, (1, 2, 0)] + sums[:, (2, 0, 1)]


def rows(points, size, owner, arms, cov):
    """Map real source samples to one side of each incident face."""
    ids, delta, w = images(points, owner, 4.*size)
    p = delta/size
    design = np.column_stack((np.ones(len(p)), p, products(p)))
    u, s, vt = np.linalg.svd(w[:, None]*design, full_matrices=False)
    require(len(s) == 10 and s[-1] > 1.e-13*s[0], "rank of quadratic curl fit")
    evaluate = np.column_stack((np.ones(len(arms)), arms/size, (products(arms)+cov)/size**2))
    weights = ((evaluate @ vt.T)/s) @ (u.T*w)
    return ids, weights


def assemble(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns=None):
    """Reconstruct H on each shared face, then scatter its two oriented flux rows."""
    n, m = len(volume), len(left)
    points = position + offset
    d = position[right]-position[left]+image
    length = np.linalg.norm(d, axis=1)
    require(np.isfinite(points).all() and np.isfinite(volume).all() and np.all(volume > 0)
            and np.all(length > 0) and n == 512, "finite, distinct B01 geometry")
    fan = surface(position, left, right, image, counts, vertices, turns)
    cov = covariance(fan)
    normal_area = d*(fan.area/length)[:, None]
    arms = np.vstack((fan.centroid-offset[left], fan.centroid-d-offset[right]))
    owner = np.r_[left, right]
    order = np.argsort(owner, kind="stable")
    incident = np.split(order, np.cumsum(np.bincount(owner, minlength=n))[:-1])
    h = np.zeros((m, n))
    for i, index in enumerate(incident):
        faces = index % m
        require(len(faces) > 4, "incomplete curl cell")
        ids, weights = rows(points, np.cbrt(volume[i]), i, arms[index], cov[faces])
        # Multiple lifts of the same real cell receive one potential.
        np.add.at(h, (faces[:, None], ids), .5*weights)
        h[faces, i] += .5*(1.-weights.sum(axis=1))
    require(np.max(abs(h.sum(axis=1)-1.)) <= ABSOLUTE, "face constant")
    g = np.empty((3, n, n))
    for i, index in enumerate(incident):
        faces = index % m
        flux = normal_area[faces]*np.where(index[:, None] < m, 1., -1.)
        g[:, i] = (flux.T @ h[faces])/volume[i]
    op = Curl(g, volume)
    require(np.isfinite(g).all() and np.all(op.diagonal() > 0), "invalid normal diagonal")
    return op


def verify(op, state, rates, source, dt, stage):
    """Use only the physical and geometric rates as input to the defect check."""
    n = len(op.volume)
    require(stage in ("OLD", "STAR") and math.isfinite(dt) and dt > 0
            and state.shape == (n, 12) and rates.shape == (n, 30) and source.shape == (n, 9)
            and all(np.isfinite(x).all() for x in (state, rates, source)), "stage data")
    target, geometry, defect = np.split(source, 3, axis=1)
    field = error(op.apply(state[:, POTENTIAL])+GUIDE-state[:, FIELD], "field", ABSOLUTE)
    raw = op.apply(rates[:, 24:27])
    residual = error(target-geometry-raw-defect, "magnetic defect", ABSOLUTE)
    h = dt if stage == "OLD" else .5*dt
    rhs = h*op.dual(defect)
    scale = float(np.linalg.norm(rhs))
    z = rates[:, 27:30]
    diagonal = op.diagonal()
    require(math.isfinite(scale) and np.isfinite(diagonal).all() and np.all(diagonal > 0),
            "positive finite screen")
    if scale <= FLOOR:
        require(not z.any(), "nonzero increment below RHS floor")
    rotation = op.dual(op.apply(z))
    lhs = rotation + diagonal*z

    def norm(x):
        result = float(np.linalg.norm(x))/(scale if scale > FLOOR else 1.)
        require(math.isfinite(result), "nonfinite normal residual")
        return result

    normal = norm(lhs-rhs)
    require(normal <= NORMAL, f"screened normal residual {normal}")
    return dict(field=field, defect=residual, normal=normal, rhs=scale,
                unscreened=norm(rotation-rhs),
                swapped=norm(lhs-(.5 if stage == "OLD" else 2.)*rhs),
                static=norm(lhs-h*op.dual(defect+geometry)))
