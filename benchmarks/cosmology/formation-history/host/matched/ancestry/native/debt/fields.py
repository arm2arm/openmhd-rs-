"""Conserved heat, deferred work and disjoint spatial and phase inventories."""
from itertools import product
from math import fsum

import numpy as np
from scipy.spatial import cKDTree

from cosmic_groups import require
from lineage import WIDTH

GM = 5/3-1
BOLTZMANN = 0.0082544
NEUTRAL = 1.22
IONIZED = .588
TOL = 1e-10


def heat(gas):
    mass, volume = gas[:, 3], gas[:, 15]
    require(np.isfinite(gas).all() and (mass > 0).all() and (volume > 0).all(), "gas state")
    kinetic = .5*(gas[:, 4:7]**2).sum(axis=1)/mass
    u = gas[:, 7]-kinetic
    kept = gas[:, 11]*(mass/volume)**GM/GM
    require((u > 0).all() and (kept > 0).all(), "nonpositive pressure or entropy")
    scale = abs(gas[:, 7])+kinetic+kept
    err = abs(kept-u)
    residual = float((err/scale).max())
    require(residual <= TOL, "inconsistent entropy and energy")
    return u, kinetic, dict(max_scaled=residual, max_relative=float((err/u).max()),
                            from_entropy=fsum(kept), from_energy=fsum(u))


def phase(delta, kelvin):
    i = np.searchsorted([1., 10., 100.], delta, side="right")
    j = np.searchsorted([100., 1e4], kelvin, side="right")
    return 3*i+j


def tail(m, neg):
    """Integrate exactly the first 1% in descending negative work per unit mass."""
    order = np.argsort(-neg/m, kind="stable")
    before = np.r_[0., np.cumsum(m[order])[:-1]]
    fraction = np.clip((.01*fsum(m)-before)/m[order], 0., 1.)
    require(abs(fsum(m[order]*fraction)/fsum(m)-.01) <= TOL, "tail mass")
    total = fsum(neg)
    return fsum(neg[order]*fraction)/total if total else None


def vicinity(points, sites, r):
    """Check a periodic nearest-neighbour query with explicitly shifted local images."""
    require(0 < r < WIDTH/2 and len(sites) > 0, "vicinity geometry")
    x, y = points % WIDTH, sites % WIDTH
    distance = cKDTree(y, boxsize=WIDTH).query(x, workers=1)[0]
    primary = distance <= r
    # In a finite cube a sphere can touch the box only if each coordinate is in range.
    images = []
    for dx in product((-WIDTH, 0., WIDTH), repeat=3):
        q = y+dx
        images.append(q[np.all((q >= -r) & (q <= WIDTH+r), axis=1)])
    other = cKDTree(np.concatenate(images)).query_ball_point(x, r, return_length=True, workers=1)
    require(np.array_equal(primary, other > 0), "periodic union")
    return primary


def ratio(a, b):
    return float(a/b) if b else None


class Inventory:
    """Columns are independently additive, including the two unsigned work sums."""
    def __init__(self, m, v, u, d):
        require((m > 0).all() and (v > 0).all() and (u > 0).all(), "invalid gas inventory")
        self.data = dict(cells=np.ones(len(m)), mass=m, volume=v, heat=u,
                         negative=np.maximum(-d, 0.), positive=np.maximum(d, 0.))
        self.total = {k: fsum(y) for k, y in self.data.items()}
        require(all(np.isfinite(x) and x >= 0 for x in self.total.values()), "invalid sum")
        absolute = self.total["positive"]+self.total["negative"]
        self.net = fsum(d)
        residual = self.total["positive"]-self.total["negative"]-self.net
        require(abs(residual) <= TOL*absolute, "signed work closure")
        self.max_residual = 0.

    def partition(self, labels, size):
        require(labels.shape == self.data["mass"].shape and (labels >= 0).all()
                and (labels < size).all(), "incomplete partition")
        rows = [dict() for _ in range(size)]
        for field, column in self.data.items():
            total = self.total[field]
            parts = np.bincount(labels.astype(int), weights=column, minlength=size)
            error = abs(fsum(parts)-total)
            require((parts >= 0).all() and error <= TOL*total, "partition closure")
            self.max_residual = max(self.max_residual, ratio(error, total) or 0.)
            for row, value in zip(rows, parts, strict=True):
                row[field] = ratio(value, total)
        for row in rows:
            row["negative_per_mass_over_mean"] = ratio(row["negative"], row["mass"]) \
                if row["negative"] is not None else None
        return rows


def thermal(m, v, u, a):
    """Two constant-composition temperature proxies and the adiabatic opening scale."""
    delta = (m/v)/(fsum(m)/WIDTH**3)
    kelvin = u/m/a**2 * NEUTRAL/(1.5*BOLTZMANN)
    initial = 2.73/138/a**2*delta**GM
    mean = fsum(u)/fsum(m)/a**2/(1.5*BOLTZMANN)
    require(np.isfinite(kelvin).all() and (kelvin > 0).all(), "temperature")
    return delta, kelvin, dict(mean_neutral=mean*NEUTRAL, mean_ionized=mean*IONIZED,
                               neutral_min=float(kelvin.min()), neutral_max=float(kelvin.max()),
                               mean_over_adiabatic=fsum(m*kelvin)/fsum(m*initial),
                               low_entropy_mass=fsum(m[kelvin < .9*initial])/fsum(m),
                               max_relative_adiabatic=float(abs(kelvin/initial-1).max()))


def regions(gas, u, a, cohort, side):
    m, v, d = gas[:, 3], gas[:, 15], gas[:, 10]
    detail = Inventory(m, v, u, d)
    delta, temp, proxy = thermal(m, v, u, a)
    x = gas[:, 12:15] % WIDTH
    octants = (x >= WIDTH/2).astype(int) @ np.array([4, 2, 1])
    near = vicinity(x, cohort, WIDTH/side)
    labels = phase(delta, temp)
    by_phase = detail.partition(labels, 12)
    by_octant = detail.partition(octants, 8)
    peak = max(range(8), key=lambda k: by_octant[k]["negative"] or 0.)
    cuts = {"cool_diffuse": (delta < 10) & (temp < 1e4), "underdense": delta < 1.,
            "hot": temp >= 1e4, "dense": delta >= 10, "nonpositive_shown": u+d <= 0,
            "negative_cells": d < 0, "reference_near": near}
    partitions = {key: detail.partition(mask, 2)[1] for key, mask in cuts.items()}
    neg = detail.total["negative"]
    old = detail.total["positive"]
    return dict(thermal=proxy, sums=detail.total, signed_work=detail.net,
                signed_over_heat=detail.net/fsum(u), absolute_over_heat=(neg+old)/fsum(u),
                tail_mass_one_percent=tail(m, detail.data["negative"]),
                octant=by_octant, peak_octant=peak, phase=by_phase, selections=partitions,
                partition_residual=detail.max_residual)
