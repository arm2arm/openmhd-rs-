"""Independent product-cell assignment, predictor and swept-volume checks."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from moving import faces, require, weights


def slab_axis(q, k):
    """Expand a vector in physical direction k onto arrays in z,y,x order."""
    return q.reshape(tuple(len(q) if j == k else 1 for j in (2, 1, 0)))


def rates(lines, gas, h, corrected):
    """Volume-weighted gas advection and a single capped centroid correction."""
    n = len(lines)
    volume = gas[:, 8].reshape((n,)*3)
    velocity = gas[:, 1:4]/gas[:, :1]
    result = np.empty((n, 3))
    cap = .1*np.sqrt(5/3*gas[:, 9]*gas[:, 8]/gas[:, 0]).min()/np.sqrt(3.)
    for k in range(3):
        axes = tuple(j for j in range(3) if j != 2-k)
        normal = velocity[:, k].reshape(volume.shape)
        u = (normal*volume).sum(axis=axes)/volume.sum(axis=axes)
        if corrected:
            predicted = lines[:, k]+h*u
            right = faces(predicted)
            center = .5*(right+np.r_[right[-1]-1., right[:-1]])
            u += np.clip((center-predicted)/h, -cap, cap)
        result[:, k] = u
    return result


class Product:
    """Integrate periodic CIC on all three displaced intervals of every cell."""
    def __init__(self, lines, m):
        self.n, self.m = len(lines), m
        self.front = np.stack([faces(x) for x in lines.T], axis=1)
        edges = np.vstack([self.front[-1]-1., self.front])
        self.width = np.diff(edges, axis=0)
        require(np.all(self.width > 0), "collapsed interval")
        self.axis = [weights(e, m) for e in edges.T]
        self.volume = self.area(0)*slab_axis(self.width[:, 0], 0)

    def area(self, k):
        a, b = (k+1)%3, (k+2)%3
        return slab_axis(self.width[:, a], a)*slab_axis(self.width[:, b], b)

    def deposit(self, mass):
        return np.einsum("ai,bj,ck,cba->kji", *self.axis, mass, optimize=True)

    def gather(self, potential):
        return np.einsum("ai,bj,ck,kji->cba", *self.axis, potential, optimize=True)

    def sweep(self, end):
        """Integrate a quadratic face area over one affine path exactly."""
        result = np.empty(self.volume.shape+(3,))
        for k in range(3):
            a, b = (k+1)%3, (k+2)%3
            width = (self.width+end.width)/2
            mid = slab_axis(width[:, a], a)*slab_axis(width[:, b], b)
            delta = slab_axis(end.front[:, k]-self.front[:, k], k)
            result[..., k] = delta*(self.area(k)+4*mid+end.area(k))/6
        return result

    def change_integral(self, end, field):
        """Telescope changes of the unnormalized integral one axis at a time."""
        before, after = [[q*s[:, None] for q, s in zip(box.axis, box.width.T, strict=True)]
                         for box in (self, end)]
        change = np.zeros_like(self.volume)
        for k in range(3):
            terms = after[:k]+[after[k]-before[k]]+before[k+1:]
            change += np.einsum("ai,bj,ck,kji->cba", *terms, field, optimize=True)
        return change
