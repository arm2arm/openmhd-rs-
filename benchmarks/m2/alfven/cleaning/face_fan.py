"""States and induction of a smooth pressure-blended HLLD fan in vector coordinates."""
from dataclasses import dataclass

import numpy as np

from donor import dot
from replay import require
from scalar import GAMMA


def times(x, v):
    return x[:, None]*v


def tangent(v, n):
    return v - times(dot(v, n), n)


@dataclass
class State:
    rho: np.ndarray
    vn: np.ndarray
    vt: np.ndarray
    bt: np.ndarray
    energy: np.ndarray

    def valid(self, bn):
        pressure = self.energy - .5*(self.rho*(self.vn**2+dot(self.vt, self.vt)) + bn**2+dot(self.bt, self.bt))
        require(np.all(self.rho > 0) and np.all(pressure > 0) and np.isfinite(pressure).all(),
                "invalid fan state")

    def induction(self, bn):
        return times(self.vn, self.bt)-times(bn, self.vt)


def incoming(q, n, w, bn):
    rho, p = q[:, 0], q[:, 4]
    require(np.all(rho > 0) and np.all(p > 0) and np.isfinite(q).all(), "invalid primitive trace")
    v = q[:, 1:4]-w
    bt = tangent(q[:, 5:], n)
    b2 = bn**2+dot(bt, bt)
    a2 = GAMMA*p
    speed = np.sqrt(.5*(a2+b2+np.sqrt((a2-b2)**2+4.*a2*dot(bt, bt)))/rho)
    energy = p/(GAMMA-1.)+.5*(rho*dot(v, v)+b2)
    return State(rho, dot(v, n), tangent(v, n), bt, energy), p+.5*b2, speed


def star(state, speed, pressure, middle, total, bn):
    """Apply the mass, tangential and energy jumps at one outer wave."""
    rel, gap = speed-state.vn, speed-middle
    mass = state.rho*rel
    divisor = mass*gap-bn**2
    require(np.all(abs(gap) > 1.e-12*(abs(speed)+abs(middle)))
            and np.all(abs(divisor) > 1.e-12*(abs(mass*gap)+bn**2)), "degenerate star state")
    vt = state.vt - times(bn*(middle-state.vn)/divisor, state.bt)
    bt = times((mass*rel-bn**2)/divisor, state.bt)
    work = bn*((state.vn-middle)*bn + dot(state.vt, state.bt)-dot(vt, bt))
    energy = (rel*state.energy - pressure*state.vn + total*middle + work)/gap
    result = State(mass/gap, middle, vt, bt, energy)
    result.valid(bn)
    return result


def rotational(l, r, bn):
    x, y = np.sqrt(l.rho), np.sqrt(r.rho)
    sign = np.where(bn >= 0., 1., -1.)
    shared_v = (times(x, l.vt)+times(y, r.vt)+times(sign, r.bt-l.bt))/(x+y)[:, None]
    shared_b = (times(x, r.bt)+times(y, l.bt)+times(sign*x*y, r.vt-l.vt))/(x+y)[:, None]
    pair = []
    for side, coeff in ((l, -x), (r, y)):
        energy = side.energy+coeff*sign*(dot(side.vt, side.bt)-dot(shared_v, shared_b))
        pair.append(State(side.rho, side.vn, shared_v, shared_b, energy))
        pair[-1].valid(bn)
    return pair


@dataclass
class Flux:
    induction: np.ndarray
    magnetic: np.ndarray
    normal_emf: np.ndarray
    tangential_emf: np.ndarray
    hll_emf: np.ndarray


def fan(left, right, n, w, omega):
    """Global tangent vectors avoid the native solver's local coordinate frame."""
    require(np.all(abs(dot(n, n)-1.) <= 1.e-12) and np.isfinite(w).all()
            and np.all((omega > 0.) & (omega <= 1.)), "unsupported face data")
    bn = .5*dot(left[:, 5:]+right[:, 5:], n)
    l, pl, cl = incoming(left, n, w, bn)
    r, pr, cr = incoming(right, n, w, bn)
    fast = np.maximum(cl, cr)
    sl = np.minimum(l.vn, r.vn)-fast
    sr = np.maximum(l.vn, r.vn)+fast
    require(np.all((sl < 0.) & (sr > 0.)), "requires straddling signals")
    dl = l.rho*(sl-l.vn)
    dr = r.rho*(sr-r.vn)
    middle = (dr*r.vn-dl*l.vn+(pl-pr))/(dr-dl)
    total = pl+dl*(middle-l.vn)
    require(np.all((sl < middle) & (middle < sr) & (total > 0.)), "invalid contact")
    a, b = star(l, sl, pl, middle, total, bn), star(r, sr, pr, middle, total, bn)
    inner_l, inner_r = middle-abs(bn)/np.sqrt(a.rho), middle+abs(bn)/np.sqrt(b.rho)
    require(np.all((sl <= inner_l) & (inner_r <= sr)), "rotational waves outside fan")
    # Each side of the contact keeps its own density and energy.
    x, y = rotational(a, b, bn)
    return bn, middle, (l, pl, sl, a, inner_l, x), (r, pr, sr, b, inner_r, y)


def solve(left, right, n, w, omega):
    bn, middle, (l, _, sl, a, inner_l, x), (r, _, sr, b, inner_r, _) = fan(left, right, n, w, omega)
    shared = x.bt
    fl, fr = l.induction(bn), r.induction(bn)
    hlld_l = fl+times(sl, a.bt-l.bt)+times(np.minimum(inner_l, 0.), shared-a.bt)
    hlld_r = fr+times(sr, b.bt-r.bt)+times(np.maximum(inner_r, 0.), shared-b.bt)
    hlld = np.where((middle >= 0.)[:, None], hlld_l, hlld_r)
    hll = (times(sr, fl)-times(sl, fr)+times(sl*sr, r.bt-l.bt))/(sr-sl)[:, None]
    induction = hll+times(omega, hlld-hll)

    # Complete the missing component with the outer-signal average.
    magnetic = times(bn, n)+(times(sr, l.bt)-times(sl, r.bt))/(sr-sl)[:, None]
    vl, vr = sr*l.rho, -sl*r.rho
    velocity = (times(vl, l.vt)+times(vr, r.vt))/(vl+vr)[:, None]
    normal_emf = times(dot(n, np.cross(velocity, magnetic)), n)
    boost_emf = np.cross(w, magnetic)
    return Flux(induction-times(bn, w), magnetic, normal_emf,
                np.cross(n, induction)+boost_emf, np.cross(n, hll)+boost_emf)
