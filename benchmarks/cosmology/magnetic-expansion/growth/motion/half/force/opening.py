"""Source-resolved force difference for the unit periodic growth fixture."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from math import fsum, remainder, sin, sqrt, tau

LARGE = 2.8/16
SMALL = 2.8/32
AXES = range(3)
NAMES = ("gas", "dm")
NODES = ((-sqrt(.6), 5/9), (0., 8/9), (sqrt(.6), 5/9))


def shell(low, high):
    """Integral of the normalized 3D cubic spline over a radial shell."""
    if not 0. <= low <= high <= 1.:
        raise ValueError("invalid radial interval")
    if low < .5 < high:
        return shell(low, .5)+shell(.5, high)
    middle, half = .5*(high+low), .5*(high-low)
    points = ((middle+half*x, w) for x, w in NODES)
    if high <= .5:
        return half*fsum(w*32*q*q*(1-6*q*q+6*q**3) for q, w in points)
    return half*fsum(w*64*q*q*(1-q)**3 for q, w in points)


@lru_cache(maxsize=16384)
def radial(r):
    if r >= LARGE:
        return 0.
    if r == 0.:
        return (32/3)*(SMALL**-3-LARGE**-3)
    return shell(r/LARGE, min(1., r/SMALL))/r**3


def pairs(positions):
    """Yield distinct interacting pairs. One bin is strictly wider than support."""
    n = int(1/LARGE)
    cells = defaultdict(list)
    for i, p in enumerate(positions):
        if len(p) != 3 or not all(0 <= x < 1 for x in p):
            raise ValueError("position outside unit box")
        key = tuple(int(x*n) for x in p)
        for neighbor in product(*[((x-1) % n, x, (x+1) % n) for x in key]):
            for j in cells.get(neighbor, ()):
                other = positions[j]
                x = remainder(other[0]-p[0], 1.)
                if abs(x) >= LARGE:
                    continue
                y = remainder(other[1]-p[1], 1.)
                z = remainder(other[2]-p[2], 1.)
                r2 = x*x+y*y+z*z
                if r2 < LARGE**2:
                    yield i, j, (x, y, z), sqrt(r2)
        cells[key].append(i)


def scatter(positions, masses, kinds):
    """Keep changes in acceleration due to each source separately."""
    if len(positions) != len(masses) or len(masses) != len(kinds):
        raise ValueError("catalogue length")
    parts = {s: [[0., 0., 0.] for _ in positions] for s in NAMES}
    counts = Counter()
    for i, j, delta, r in pairs(positions):
        counts["-".join(sorted((kinds[i], kinds[j])))] += 1
        a, b = parts[kinds[j]][i], parts[kinds[i]][j]
        force = radial(r)*masses[i]*masses[j]
        for k in AXES:
            component = force*delta[k]
            a[k] += component
            b[k] -= component
    for series in parts.values():
        for i, g in enumerate(series):
            for k in AXES:
                g[k] /= masses[i]
    return parts, dict(counts)


def mode(xs, accelerations):
    if not xs or len(xs) != len(accelerations):
        raise ValueError("target length")
    return -2*tau/(len(xs)*.001)*fsum(
        sin(tau*x)*g for x, g in zip(xs, accelerations, strict=True))
