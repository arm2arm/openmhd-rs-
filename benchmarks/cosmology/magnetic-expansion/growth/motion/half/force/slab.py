"""Integrate the change of dark/gas force over the initial gas slabs."""
from functools import lru_cache
from math import fsum, isfinite, pi, sqrt, tau

from opening import SMALL, LARGE


def nodes():
    for sign in (-1, 1):
        radius = sqrt((3+sign*2*sqrt(6/5))/7)
        weight = (18-sign*sqrt(30))/36
        yield -radius, weight
        yield radius, weight


RULE = tuple(nodes())
SATURATION = pi*(LARGE-SMALL)*31/70


def value(q, x):
    def shell(b):
        return x*x/(2*b) if x < b else x-.5*b
    density = 32*q*q*(1-6*q*q+6*q**3) if q < .5 else 64*q*q*(1-q)**3
    return density*(shell(q*SMALL)-shell(q*LARGE))


@lru_cache(maxsize=1024)
def primitive(s):
    """Even primitive of the compact difference between the two sheet kernels."""
    x = abs(s)
    if x >= LARGE:
        return SATURATION
    edges = sorted({0., .5, min(1., x/SMALL), x/LARGE, 1.})
    terms = []
    for lo, hi in zip(edges, edges[1:]):
        mid, h = .5*(lo+hi), .5*(hi-lo)
        terms.extend(h*w*value(mid+h*node, x) for node, w in RULE)
    return tau*fsum(terms)


def integral(left, right, source):
    """Volume integral per unit dark mass over one full periodic slab."""
    if not 0 <= left < right <= 1 or not 0 <= source < 1:
        raise ValueError("invalid slab or source")
    return fsum(primitive(source+k-left)-primitive(source+k-right) for k in (-1, 0, 1))


def exchange(gas_mass, dark_mass, x):
    """The input lists hold whole-plane masses. Unit periodic box, uniform gas slabs."""
    n = len(gas_mass)
    if not n or len(dark_mass) != n or len(x) != n or not all(
            isfinite(m) and m > 0 for m in (*gas_mass, *dark_mass)):
        raise ValueError("plane catalogue")
    gas = [0.]*n
    dark = [0.]*n
    for i, m in enumerate(gas_mass):
        for j, p in enumerate(dark_mass):
            force = n*m*p*integral(i/n, (i+1)/n, x[j])
            gas[i] += force
            dark[j] -= force
    return ([a/m for a, m in zip(gas, gas_mass, strict=True)],
            [a/m for a, m in zip(dark, dark_mass, strict=True)])
