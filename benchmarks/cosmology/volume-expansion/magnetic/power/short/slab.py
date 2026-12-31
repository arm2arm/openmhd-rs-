"""Independent short gas-point projection for a transversely uniform unit cube."""

import math
from math import fsum, pi

CUTOFF = .4
H = 2.8 * .005
D = .1
SHIFT = math.erfc(CUTOFF/D)/CUTOFF
KNOTS = (0., H/2, H, .05, .1, .2, .3, CUTOFF)
GL = ((.1834346424956498, .362683783378362), (.525532409916329, .3137066458778873),
      (.7966664774136267, .2223810344533745), (.9602898564975363, .1012285362903763))


def kernel(r):
    """Shifted pair potential. Unit G. Polynomial in the compact spline radius."""
    if r >= CUTOFF:
        return 0.
    if r >= H:
        return SHIFT - math.erfc(r/D)/r
    x = r/H
    if x < .5:
        soft = -14/5 + 16*x**2/3 - 48*x**4/5 + 32*x**5/5
    else:
        soft = -16/5 + 32*x**2/3 - 16*x**3 + 48*x**4/5 - 32*x**5/15 + 1/(15*x)
    return soft/H + (math.erf(r/D)/r if r else 2/math.sqrt(pi)/D) + SHIFT


class Project:
    def __init__(self, panels, limit=2_000_000, potential=kernel):
        self.panels = panels
        self.limit = limit
        self.nodes = 0
        self.cache = {}
        self.potential = potential

    def integral(self, lo, hi, power):
        terms = []
        for a, b in zip(KNOTS, KNOTS[1:]):
            left, right = max(lo, a), min(hi, b)
            if right <= left:
                continue
            self.nodes += 8*self.panels
            if self.nodes > self.limit:
                raise ValueError("projection budget")
            half = (right-left)/(2*self.panels)
            for i in range(self.panels):
                mid = left+(2*i+1)*half
                for x, w in GL:
                    for r in (mid-half*x, mid+half*x):
                        terms.append(half*w * r**power * self.potential(r))
        return 2*pi*fsum(terms)

    def edge(self, z):
        u = min(abs(z), CUTOFF)
        if u not in self.cache:
            p = self.integral(u, CUTOFF, 1)
            self.cache[u] = (p, self.integral(0., u, 2) + u*p)
        p, j = self.cache[u]
        return p, -j if z < 0 else j

    def pair(self, separation, width):
        """Binding and axial force per unit product of masses."""
        dx = separation-round(separation)
        energy, force = [], []
        for t in (dx-1, dx, dx+1):
            p0, j0 = self.edge(t-.5*width)
            p1, j1 = self.edge(t+.5*width)
            energy.append(j1-j0)
            force.append(p0-p1)
        return fsum(energy)/width, fsum(force)/width

    def field(self, gas, points):
        energies = []
        fg = [[] for _ in gas]
        fd = [[] for _ in points]
        for i, g in enumerate(gas):
            for j, p in enumerate(points):
                u, f = self.pair(g["x"]-p["x"], g["width"])
                energies.append(u*g["mass"]*p["mass"])
                fg[i].append(f*p["mass"])
                fd[j].append(-f*g["mass"])
        return dict(u=fsum(energies), gas=list(map(fsum, fg)), dm=list(map(fsum, fd)))

    def changes(self, gas0, gas1, points0, points1):
        """Average the two orders of updating width and separation."""
        if len(gas0) != len(gas1) or len(points0) != len(points1):
            raise ValueError("different inventories")
        mass, translation, width = [], [], []
        for a, b in zip(gas0, gas1):
            for p, q in zip(points0, points1):
                if p["mass"] != q["mass"]:
                    raise ValueError("changed particle mass")
                x, y = a["x"]-p["x"], b["x"]-q["x"]
                u00 = self.pair(x, a["width"])[0]
                u01 = self.pair(x, b["width"])[0]
                u10 = self.pair(y, a["width"])[0]
                u11 = self.pair(y, b["width"])[0]
                m = .5*(a["mass"]+b["mass"])*p["mass"]
                mass.append(.5*(u00+u11)*(b["mass"]-a["mass"])*p["mass"])
                translation.append(.5*m*((u10-u00)+(u11-u01)))
                width.append(.5*m*((u01-u00)+(u11-u10)))
        return dict(mass=fsum(mass), translation=fsum(translation), width=fsum(width))
