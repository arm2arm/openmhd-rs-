"""Conservative one-dimensional moving discontinuity. No reference data or front clock."""
from dataclasses import dataclass, replace
from math import fsum, isfinite, log, sqrt

from piece import State, GAMMA, TOL, check

COUNT = 10


def cell(down, up, fraction):
    """Physical mass means, including the kinetic energy of the relative velocity."""
    g = fraction
    check(0 <= g <= 1, "layer mass")
    return State(g*down.V+(1-g)*up.V, g*down.e+(1-g)*up.e, g*down.u+(1-g)*up.u,
                 g*down.k+(1-g)*up.k+g*(1-g)*(up.u-down.u)**2/2)


@dataclass(frozen=True)
class Jump:
    lo: int
    f: float
    down: State
    up: State
    flux: float
    residual: float

    @property
    def location(self):
        return self.lo+COUNT*self.f

    def g(self, i):
        return min(1., max(0., self.location-i))

    def layer(self, i):
        return cell(self.down, self.up, self.g(i))

    @property
    def indexes(self):
        return range(self.lo, self.lo+COUNT)

    def advance(self, step_mass):
        f = self.f+self.flux*step_mass/COUNT
        check(0 < self.f < f < 1., "boundary left patch")
        return replace(self, f=f)


def mean(cells, get):
    return fsum(get(s) for s in cells)/len(cells)


def fit(cells, moved=None):
    """An initial detection or a refit on the same patch at an inherited boundary."""
    if moved is None:
        candidates = range(COUNT//2, len(cells)-COUNT//2+1)
        check(len(candidates) > 0, "missing flanks")
        edge = max(candidates, key=lambda k: cells[k-1].p-cells[k].p)
        lo = edge-COUNT//2
    else:
        lo = moved.lo
    patch = cells[lo:lo+COUNT]
    check(len(patch) == COUNT, "short stencil")
    V = mean(patch, lambda s: s.V)
    u = mean(patch, lambda s: s.u)
    # Use the central second moment so uniform translations do not pollute internal energy.
    available = mean(patch, lambda s: s.e+s.k+(s.u-u)**2/2)
    vu = mean(patch[-2:], lambda s: s.V)
    if moved is None:
        vd = mean(patch[:2], lambda s: s.V)
        check(mean(patch[:2], lambda s: s.p) >= 2*mean(patch[-2:], lambda s: s.p)
              and mean(patch[:2], lambda s: s.u) < mean(patch[-2:], lambda s: s.u)
              and vd < V < vu, "no initial shock")
        f = (vu-V)/(vu-vd)
    else:
        f = moved.f
        vd = (V-(1-f)*vu)/f
    a, b = GAMMA+1, GAMMA-1
    check(0 < f < 1 and 0 < vd < vu and a*vd > b*vu, "shock domain")
    ratio = (a*vu-b*vd)/(a*vd-b*vu)
    pu = available/((f*ratio*vd+(1-f)*vu)/b+f*(1-f)*(ratio-1)*(vu-vd)/2)
    j = sqrt((ratio-1)*pu/(vu-vd))
    w = j*(vu-vd)
    d = State(vd, ratio*pu*vd/b, u-(1-f)*w)
    up = State(vu, pu*vu/b, u+f*w)
    check(j > 0 and d.entropy > up.entropy, "noncompressive jump")
    residual = max(abs(j*(up.V-d.V)-(up.u-d.u)), abs(j*(up.u-d.u)-(d.p-up.p)),
                   abs(j*(d.moments()[5]-up.moments()[5])-(up.p*up.u-d.p*d.u)),
                   abs(d.e-up.e-(d.p+up.p)*(up.V-d.V)/2))
    check(residual <= TOL, "jump relations")
    return Jump(lo, f, d, up, j, residual)


def remap(cells, shock, mass):
    """A signed outward prefix. A face transfers a quantity into one layer and out of the next."""
    prefixes = [(0., 0., 0.)]
    kin, heat, result = [], [], []
    for i in shock.indexes:
        old, new = cells[i], shock.layer(i)
        a, b = old.moments(), new.moments()
        prefixes.append(tuple(t+mass*(b[k]-a[k]) for t, k in zip(prefixes[-1], (1, 2, 5))))
        kin.append(mass*(b[4]-a[4]))
        heat.append(mass*(new.e-old.e))
        result.append(new)
    closure = max(*(abs(x) for x in prefixes[-1]), abs(fsum(kin)+fsum(heat)))
    check(closure <= TOL, "patch moments")
    return dict(edges=prefixes, thermal=fsum(heat), kinetic=fsum(kin), closure=closure,
                layers=result)


def mismatch(a, b, velocity):
    """Can the conservative remap change be carried by a native pressure impulse alone?"""
    changes = [tuple(y-x for x, y in zip(l, r)) for l, r in zip(a["edges"], b["edges"])]
    check(len(changes) == len(velocity) == COUNT+1, "patch faces")
    return dict(volume=max(abs(v) for v, _, _ in changes),
                impulse=max(abs(p) for _, p, _ in changes),
                power_error=max(abs(e-u*p) for u, (_, p, e) in zip(velocity, changes)))


def transport(old, moved, mass, dt):
    """Each mass face uses one time-integrated flux in its two incident layers."""
    d, u = old.down, old.up
    distance = moved.location-old.location
    check(distance > 0, "backward crossing")
    fluxes = []
    for k in range(old.lo, old.lo+COUNT+1):
        inside = min(1., max(0., (moved.location-k)/distance))
        fluxes.append(tuple(dt*(inside*x+(1-inside)*y) for x, y in
                            ((d.u, u.u), (d.p, u.p), (d.p*d.u, u.p*u.u))))
    peak = 0.
    for i, l, r in zip(old.indexes, fluxes, fluxes[1:]):
        a, b = old.layer(i).moments(), moved.layer(i).moments()
        jump = (l[0]-r[0], r[1]-l[1], r[2]-l[2])
        peak = max(peak, *(abs(mass*(b[k]-a[k])-flow) for k, flow in zip((1, 2, 5), jump)))
    check(peak <= TOL, "time-integrated shared flux")
    return peak


def pressure(old, moved, i, start, end):
    """Test a local pressure for the proposed crossing work on the measured path."""
    fraction = moved.g(i)-old.g(i)
    gain = fraction*(old.down.e-old.up.e)
    if fraction <= 0:
        return None, "outside", gain
    if start.V <= end.V:
        return None, "expansion", gain
    p = gain/(start.V-end.V)
    if not (isfinite(p) and 0 < old.up.p <= p <= old.down.p):
        return None, "bracket", gain
    if start.e+gain < start.e*(start.V/end.V)**(GAMMA-1):
        return None, "reversible", gain
    return p, "corrected", gain


def entropy_changes(old, new):
    """Entropy changes of the ordered mass strips, without assigning a mixed entropy to each."""
    return dict(down=log(new.down.entropy/old.down.entropy),
                up=log(new.up.entropy/old.up.entropy),
                swept=log(new.down.entropy/old.up.entropy))
