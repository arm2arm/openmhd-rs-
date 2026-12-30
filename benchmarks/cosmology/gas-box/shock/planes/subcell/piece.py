"""Conservative subcell diagnostics on equal-mass intervals, independent of the front."""
from dataclasses import dataclass, asdict
import json
from math import fsum, isfinite, sqrt
from pathlib import Path

GAMMA = 5 / 3
TOL = 1e-12


def check(ok, label):
    if not ok:
        raise ValueError(label)


def save(path, data):
    Path(path).write_text(json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n")


@dataclass(frozen=True)
class State:
    V: float
    e: float
    u: float
    k: float = 0.

    def __post_init__(self):
        check(all(map(isfinite, (self.V, self.e, self.u, self.k))) and
              min(self.V, self.e, self.p) > 0 and self.k >= 0, "positive state")

    @property
    def p(self):
        return (GAMMA-1)*self.e/self.V

    @property
    def entropy(self):
        return self.p*self.V**GAMMA

    def moments(self):
        kin = self.k+self.u**2/2
        return (1., self.V, self.u, self.e, kin, kin+self.e)

    def report(self):
        return dict(asdict(self), p=self.p)


@dataclass(frozen=True)
class Split:
    reason: str
    f: float = 0.
    down: State | None = None
    up: State | None = None
    needed: float = 0.
    used: float = 0.
    closure: float = 0.

    @property
    def supported(self):
        return self.reason == "split"


def observed(V, e, left, right):
    """The energy variance of a linear velocity profile, per unit mass."""
    return State(V, e, (left+right)/2, (right-left)**2/24)


def reconstruct(d, c, u):
    """D,C,U are local states in order of increasing distance from the plane."""
    if not d.p > c.p > u.p or d.p < 2*u.p:
        return Split("pressure")
    if not d.V < c.V < u.V:
        return Split("volume")
    if not d.u <= c.u <= u.u or u.u <= d.u:
        return Split("velocity")
    if d.e <= u.e:
        return Split("heat")
    f = (u.V-c.V)/(u.V-d.V)
    g = 1-f
    if min(f, g) <= TOL:
        return Split("fraction")
    scale = c.e/(f*d.e + g*u.e)
    jump = min(u.u-d.u, (c.u-d.u)/g, (u.u-c.u)/f, sqrt(2*c.k/(f*g)))
    used = f*g*jump**2/2
    remaining = c.k-used
    check(remaining >= -TOL, "unresolved kinetic energy")
    down = State(d.V, d.e*scale, c.u-g*jump, max(0., remaining))
    up = State(u.V, u.e*scale, c.u+f*jump, max(0., remaining))
    terms = zip(down.moments(), up.moments(), c.moments())
    closure = max(abs(f*a+g*b-val) for a, b, val in terms)
    check(closure <= TOL and d.u-TOL <= down.u <= up.u <= u.u+TOL, "split closure")
    return Split("split", f, down, up, f*g*(u.u-d.u)**2/2, used, closure)


def trial(split, v0, v1, e0):
    """Return a pressure only for an entropy-admissible fixed-path compression."""
    if not split.supported:
        return None, split.reason
    if v1 >= v0:
        return None, "no compression"
    if split.down.entropy < split.up.entropy:
        return None, "jump entropy"
    pressure = (split.down.p+split.up.p)/2
    if e0-pressure*(v1-v0) < e0*(v0/v1)**(GAMMA-1):
        return None, "reversible"
    return pressure, "corrected"


def integral(masses, states, start, end):
    """Integrate subintervals of constant states. Positions are in units of one fine interval."""
    check(0 <= start < end <= len(masses) == len(states), "overlap interval")
    w = [mass*max(0., min(i+1, end)-max(i, start)) for i, mass in enumerate(masses)]
    cells = [s.moments() for s in states]
    sums = [fsum(x*a for x, a in zip(w, column)) for column in zip(*cells)]
    mass, volume, momentum, heat, kinetic, total = sums
    check(mass > 0, "zero overlap mass")
    variance = fsum(x*(s.k+(s.u-momentum/mass)**2/2) for x, s in zip(w, states))
    check(abs(kinetic - momentum**2/(2*mass)-variance) <= TOL, "part variance")
    return dict(mass=mass, volume=volume, momentum=momentum, heat=heat, kinetic=kinetic,
                total=total, variance=variance)


def partition(masses, states, f):
    count = len(masses)
    all_gas = integral(masses, states, 0, count)
    d = integral(masses, states, 0, f*count)
    u = integral(masses, states, f*count, count)
    closure = max(abs(all_gas[k]-d[k]-u[k]) for k in all_gas if k != "variance")
    within = d["variance"]+u["variance"]
    between = d["mass"]*u["mass"]/all_gas["mass"]*(d["momentum"]/d["mass"]
                                                   - u["momentum"]/u["mass"])**2/2
    closure = max(closure, abs(all_gas["variance"]-within-between))
    check(closure <= TOL, "recombination")
    return dict(down=d, up=u, all=all_gas, within=within, between=between, closure=closure)
