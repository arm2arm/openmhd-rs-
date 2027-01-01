"""Finite-volume shock advancement. No native interior samples or exact front clock."""
from dataclasses import dataclass, replace
from math import fsum, isfinite, log, sqrt

from jump import COUNT
from piece import GAMMA, State, TOL, check


@dataclass(frozen=True)
class Edge:
    u: float
    p: float

    def rates(self, boost):
        """A left edge supplies inward velocity, negative traction and negative work."""
        u = self.u-boost
        check(self.p > 0 and isfinite(u) and isfinite(self.p), "boundary flux")
        return (0., u, -self.p, -self.p*u)


def traction(p, mass, dt, du_left, du_right):
    a = mass/(6*dt)
    return p-a*(2*du_left+du_right), p+a*(du_left+2*du_right)


def velocity_change(s, pressure):
    g = GAMMA
    if pressure >= s.p:
        return (pressure-s.p)*sqrt(2*s.V/((g+1)*pressure+(g-1)*s.p))
    return 2*sqrt(g*s.p*s.V)/(g-1)*((pressure/s.p)**((g-1)/(2*g))-1)


def flux(j, gas):
    return (j, j*gas.V-gas.u, j*gas.u+gas.p, j*(gas.e+gas.u**2/2)+gas.p*gas.u)


@dataclass(frozen=True)
class Wave:
    j: float
    star: State
    upstream: State
    transfer: tuple
    peak: float


def riemann(d, u):
    """Solve both wave branches on D and a compressive shock on U."""
    def error(p):
        return velocity_change(d, p)+velocity_change(u, p)-(u.u-d.u)

    lo, hi = u.p, max(d.p, u.p)
    check(error(lo) < 0, "no outgoing shock")
    for _ in range(64):
        if error(hi) >= 0:
            break
        hi *= 2
    check(error(hi) >= 0, "shock bracket")
    for _ in range(64):
        p = (lo+hi)/2
        if error(p) <= 0:
            lo = p
        else:
            hi = p
    p = (lo+hi)/2
    a, b = GAMMA+1, GAMMA-1
    j = sqrt((a*p+b*u.p)/(2*u.V))
    v = u.V*(b*p+a*u.p)/(a*p+b*u.p)
    star = State(v, p*v/b, u.u-velocity_change(u, p))
    check(p > u.p and star.entropy > u.entropy, "noncompressive wave")
    flow = flux(j, u)
    peak = max(abs(error(p)), *(abs(x-y) for x, y in zip(flow, flux(j, star))))
    check(peak <= TOL, "shared moving face")
    return Wave(j, star, u, flow, peak)


@dataclass(frozen=True)
class Volume:
    """Mass, width, momentum and energy in a fixed translated velocity frame."""
    m: float
    h: float
    momentum: float
    energy: float

    @classmethod
    def initial(cls, state, m, boost):
        u = state.u-boost
        return cls(m, m*state.V, m*u, m*(state.e+u*u/2))

    def state(self, boost=0.):
        check(self.m > 0 and self.h > 0, "empty volume")
        u = self.momentum/self.m
        return State(self.h/self.m, self.energy/self.m-u*u/2, u+boost)

    def totals(self, boost=0.):
        return (self.m, self.h, self.momentum+self.m*boost,
                self.energy+boost*self.momentum+self.m*boost**2/2)

    def advance(self, rate, dt):
        result = Volume(*(x+dt*r for x, r in zip(self.totals(), rate)))
        result.state()
        return result


@dataclass(frozen=True)
class Patch:
    lo: int
    mass: float
    boost: float
    down: Volume
    up: Volume
    parcels: tuple

    @classmethod
    def initial(cls, jump, mass):
        w = jump.down.u
        md, mu = COUNT*mass*jump.f, COUNT*mass*(1-jump.f)
        return cls(jump.lo, mass, w, Volume.initial(jump.down, md, w),
                   Volume.initial(jump.up, mu, w), ((md, jump.down.entropy**(1/GAMMA)),))

    @property
    def location(self):
        return self.lo+self.down.m/self.mass

    def g(self, i):
        return min(1., max(0., self.location-i))

    def totals(self):
        return tuple(a+b for a, b in zip(self.down.totals(self.boost), self.up.totals(self.boost)))

    def kinetic(self):
        d, u = self.down, self.up
        bulk = (d.momentum+u.momentum)**2/(2*(d.m+u.m))
        relative = d.m*u.m/(2*(d.m+u.m))*(d.state().u-u.state().u)**2
        heat = d.m*d.state().e+u.m*u.state().e
        residual = abs(d.energy+u.energy-bulk-relative-heat)
        check(residual <= TOL, "relative kinetic energy")
        return relative, residual


def edge_change(left, right, dt):
    return tuple(dt*(x-y) for x, y in zip(left.rates(0.), right.rates(0.)))


def advance(model, left, right, dt):
    """Heun update with one antisymmetric mass-face flux and two fixed exterior rates."""
    d, u = model.down, model.up
    l, r = left.rates(model.boost), right.rates(model.boost)

    def step(flow):
        inner = tuple(x+y for x, y in zip(l, flow))
        outer = tuple(-x-y for x, y in zip(r, flow))
        return d.advance(inner, dt), u.advance(outer, dt)

    w0 = riemann(d.state(), u.state())
    pred_d, pred_u = step(w0.transfer)
    w1 = riemann(pred_d.state(), pred_u.state())
    face = tuple((a+b)/2 for a, b in zip(w0.transfer, w1.transfer))
    next_d, next_u = step(face)
    swept = face[0]*dt
    old_coefficient = fsum(m*a for m, a in model.parcels)
    new_coefficient = next_d.h*next_d.state().p**(1/GAMMA)
    added = (new_coefficient-old_coefficient)/swept
    check(swept > 0 and added > 0 and isfinite(added), "swept entropy coefficient")
    result = replace(model, down=next_d, up=next_u, parcels=model.parcels+((swept, added),))
    relative, kin_error = result.kinetic()
    budget = edge_change(left, right, dt)
    residual = max(abs(b-a-change) for a, b, change in zip(model.totals(), result.totals(), budget))
    peak = max(kin_error, residual, w0.peak, w1.peak)
    check(peak <= TOL, "exterior conservation")
    div = w0.j+w1.j
    jump = fsum(w.j*(w.star.e-w.upstream.e) for w in (w0, w1))/div
    ref_s = fsum(w.j*log(w.star.entropy/w.upstream.entropy) for w in (w0, w1))/div
    entropy = dict(up=log(next_u.state().entropy/u.state().entropy),
                   average_down=log(next_d.state().entropy/d.state().entropy),
                   persistent_down=0., swept=log(added**GAMMA/u.state().entropy), predicted=ref_s)
    observed = dict(closure=peak, boundary=residual, relative=relative, swept=swept,
                    advected_energy=dt*fsum(w.j*w.upstream.moments()[5] for w in (w0, w1))/2,
                    pressure_work=dt*fsum(w.upstream.u*w.upstream.p for w in (w0, w1))/2,
                    entropy=entropy, jump=jump, low=(w0.upstream.p+w1.upstream.p)/2,
                    high=(w0.star.p+w1.star.p)/2)
    return result, observed


def profile(model):
    """Ordered downstream parcels are isobaric. Keep the last element upstream."""
    d, u = model.down.state(model.boost), model.up.state(model.boost)
    parcels = []
    peak = 0.
    for mass, a in model.parcels:
        v = a/d.p**(1/GAMMA)
        s = State(v, d.p*v/(GAMMA-1), d.u)
        peak = max(peak, abs(s.entropy-a**GAMMA))
        parcels.append((mass, s))
    parcels.append((model.up.m, u))
    bins = [[] for _ in range(COUNT)]
    start = 0.
    for mass, state in parcels:
        end = start+mass/model.mass
        for i in range(COUNT):
            overlap = min(i+1., end)-max(i, start)
            if overlap > 0:
                bins[i].append((overlap, state))
        start = end
    means = []
    for group in bins:
        value = [fsum(a*s.moments()[k] for a, s in group) for k in range(6)]
        speed = value[2]
        variance = fsum(a*(s.u-speed)**2/2 for a, s in group)
        gas = State(value[1], value[3], speed, variance)
        peak = max(peak, *(abs(x-y) for x, y in zip(value, gas.moments())))
        means.append(gas)
    got = [model.mass*fsum(s.moments()[k] for s in means) for k in (0, 1, 2, 5)]
    peak = max(peak, *(abs(x-y) for x, y in zip(got, model.totals())))
    check(peak <= TOL, "parcel profile closure")
    return means, bins, peak


def pressure(old, new, info, i, start, end):
    fraction = new.g(i)-old.g(i)
    gain = fraction*info["jump"]
    if fraction <= 0:
        return None, "outside", gain
    if start.V <= end.V:
        return None, "expansion", gain
    p = gain/(start.V-end.V)
    if not (0 < info["low"] <= p <= info["high"]):
        return None, "bracket", gain
    if start.e+gain < start.e*(start.V/end.V)**(GAMMA-1):
        return None, "reversible", gain
    return p, "corrected", gain


def admissible(before, proposed, parcels):
    """Monotonicity toward the independently advanced parcel profile in both fields."""
    def cost(s, field):
        return fsum(w*abs(getattr(s, field)-getattr(x, field)) for w, x in parcels)
    return all(cost(proposed, key) <= cost(before, key) for key in ("e", "p"))
