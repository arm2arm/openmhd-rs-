"""Fixed-path material entropy and energy ledgers. No exact shock data enter the trial."""
from dataclasses import dataclass
from math import exp, fsum, isfinite, log

from piece import GAMMA, State, TOL, check


@dataclass(frozen=True)
class Layer:
    gas: State
    split: object

    def pieces(self):
        if not self.split.supported:
            return [(1., self.gas)]
        q = self.split
        return [(q.f, q.down), (1-q.f, q.up)]


def entropy(gas):
    return log(gas.entropy/(3/5))


def budget(layer):
    """Extensive quantities here are per unit interval mass."""
    pieces = layer.pieces()
    c = layer.gas
    expected = c.moments()
    got = [fsum(a*s.moments()[j] for a, s in pieces) for j in range(len(expected))]
    within = fsum(a*s.k for a, s in pieces)
    between = fsum(a*(s.u-c.u)**2/2 for a, s in pieces)
    error = max(abs(c.k-within-between), *(abs(a-b) for a, b in zip(expected, got)))
    check(error <= TOL, "component moments")
    return dict(closure=error, mixed=entropy(c), material=fsum(a*entropy(s) for a, s in pieces),
                bulk=c.u**2/2, within=within, between=between, heat=c.e)


def transfer(old, new):
    """Follow common mass strips. Signed increments include the unresolved kinetic energy."""
    a, b = old.split, new.split
    check(a.supported and b.supported, "two splits required")
    strips = (("dd", min(a.f, b.f), a.down, b.down),
              ("ud", max(0., b.f-a.f), a.up, b.down),
              ("du", max(0., a.f-b.f), a.down, b.up),
              ("uu", 1-max(a.f, b.f), a.up, b.up))
    out = {}
    for key, mass, here, there in strips:
        if mass > 0.:
            out[key] = dict(mass=mass, ds=entropy(there)-entropy(here),
                            heat=mass*(there.e-here.e),
                            kinetic=mass*((there.u**2-here.u**2)/2+there.k-here.k))
    e = fsum(r["heat"] for r in out.values())
    k = fsum(r["kinetic"] for r in out.values())
    ds = fsum(r["mass"]*r["ds"] for r in out.values())
    error = max(abs(e-new.gas.e+old.gas.e),
                abs(k-new.gas.moments()[4]+old.gas.moments()[4]),
                abs(ds-budget(new)["material"]+budget(old)["material"]))
    check(error <= TOL, "observed material transfer")
    return out, error


@dataclass
class Work:
    reason: str
    raw: float | None = None
    parts: list | None = None
    delta: dict | None = None
    closure: float = 0.

    @property
    def accepted(self):
        return self.reason == "corrected"


def candidate(old, mid, new):
    """Project a measured crossing onto isentropic persistent gas and a shocked transfer."""
    a, b, c = old.split, mid.split, new.split
    if not (a.supported and b.supported and c.supported):
        return Work("unsupported")
    change = old.gas.V-new.gas.V
    if change <= 0:
        return Work("expansion")
    if c.f <= a.f:
        return Work("backward")
    if b.down.entropy < b.up.entropy:
        return Work("jump entropy")
    ds = log(b.down.entropy/b.up.entropy)
    segments = (("dd", a.f, a.down, c.down, 0.),
                ("ud", c.f-a.f, a.up, c.down, ds),
                ("uu", 1-c.f, a.up, c.up, 0.))
    pieces, delta, err = [], {}, 0.
    for name, m, start, end, gain in segments:
        if m == 0:
            continue
        energy = start.e*(start.V/end.V)**(GAMMA-1)*exp(gain)
        final = State(end.V, energy, end.u, end.k)
        actual = entropy(final)-entropy(start)
        check(actual >= -TOL, "component entropy")
        err = max(err, abs(actual-gain))
        pieces.append((m, final))
        delta[name] = dict(mass=m, ds=actual, heat=m*(energy-start.e),
                           kinetic=m*((final.u**2-start.u**2)/2+final.k-start.k))
    e1 = fsum(m*s.e for m, s in pieces)
    p = (e1-old.gas.e)/change
    check(isfinite(p), "trial pressure")
    thermal = fsum(v["heat"] for v in delta.values())
    motion = fsum(v["kinetic"] for v in delta.values())
    target = new.gas.moments()[4]+e1
    err = max(err, abs(fsum(m*s.moments()[5] for m, s in pieces)-target),
              abs(thermal-p*change), abs(old.gas.moments()[5]+thermal+motion-target),
              abs(fsum(m for m, s in pieces)-1),
              abs(fsum(m*s.V for m, s in pieces)-new.gas.V),
              abs(fsum(m*s.u for m, s in pieces)-new.gas.u))
    check(err <= TOL, "trial material transfer")
    reason = "corrected"
    if not (0 < b.up.p <= p <= b.down.p):
        reason = "bracket"
    elif e1 < old.gas.e*(old.gas.V/new.gas.V)**(GAMMA-1):
        reason = "reversible"
    return Work(reason, p, pieces, delta, err)
