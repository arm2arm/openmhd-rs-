"""Periodic layer potentials for long and short gravity in the unit cube."""

from math import fsum
from pathlib import Path
import sys

BASE = Path(__file__).resolve().parents[1]
if (BASE/"power.py").is_file():
    sys.path[:0] = [str(BASE), str(BASE/"short"), str(BASE/"long")]

from planar import Sample
from slab import CUTOFF, Project


class Layers(Project):
    """Integrate the short potential over both members of a slab pair."""

    def __init__(self, panels, **kwargs):
        super().__init__(panels, **kwargs)
        self.moments = {}

    def second(self, z):
        x = abs(z)
        u = min(x, CUTOFF)
        if u not in self.moments:
            p, _ = self.edge(u)
            self.moments[u] = (self.integral(0., u, 2),
                               .5*(u*u*p-self.integral(0., u, 3)))
        # Beyond the support of P, J is constant and F is still linear.
        slope, offset = self.moments[u]
        return x*slope+offset

    def rectangle(self, dx, w, v):
        """Potential averaged over two axial intervals, per mass product."""
        dx -= round(dx)
        terms = []
        for center in (dx-1, dx, dx+1):
            if abs(center) >= CUTOFF + .5*(w+v):
                continue
            for sign in (-1, 1):
                edge = center+sign*.5*w
                terms.extend([sign*self.second(edge+.5*v), -sign*self.second(edge-.5*v)])
        return fsum(terms)/(w*v)

    def target(self, a, b):
        """Target potential, minus position derivative and width derivative."""
        dx = a.x-b.x
        w, v = a.width, b.width
        if not w:
            value, accel = self.pair(-dx, v)
            return Sample(value, -accel, -accel, 0.)
        if v:
            value = self.rectangle(dx, w, v)
            lo, hi = [self.pair(dx+s*w/2, v)[0] for s in (-1, 1)]
        else:
            value = self.pair(dx, w)[0]
            dx -= round(dx)
            lo, hi = [fsum(self.edge(dx+i+s*w/2)[0] for i in (-1, 0, 1)) for s in (-1, 1)]
        accel = (lo-hi)/w
        return Sample(value, accel, accel, (.5*(lo+hi)-value)/w)

    def gather(self, targets, sources):
        def one(a):
            rows = [(b.mass, self.target(a,b)) for b in sources]
            return Sample(*(fsum(m*getattr(s,key) for m,s in rows)
                            for key in ("phi", "spectral", "binding", "width")))
        return [one(a) for a in targets]

    def solve(self, state, n):
        gas, dm = state[:n], state[n:]
        return {"sg": self.gather(gas,gas),
                "sx": self.gather(gas,dm)+self.gather(dm,gas)}
