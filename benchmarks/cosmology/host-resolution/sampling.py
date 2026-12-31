"""Pure arithmetic for the archived resolution experiment. Lengths are cMpc/h."""

from fractions import Fraction
from itertools import product
import math
import statistics

BOX = 50.
H = .678
MASS = 1.3271244e30 / 6.67430e-11   # 10^10 solar masses in kg
LENGTH = 3.085677581491367e22        # Mpc in m
KEEP = 64
CUTS = (KEEP, 100)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def density_factor(a):
    """Code density to physical kg/m^3."""
    require(math.isfinite(a) and a > 0, "epoch")
    return MASS / LENGTH**3 * H**2 / a**3


def probe(masses, volumes, radius, a, threshold):
    """Aperture sample measures. These independent probes can overlap."""
    count = len(masses)
    require(count == len(volumes) and radius > 0 and threshold > 0, "probe")
    if not count:
        return dict(cells=0, effective=0., across=None, max_density=None, above=0)
    require(all(math.isfinite(v) and v > 0 for row in (masses, volumes) for v in row),
            "invalid gas sample")
    scale = density_factor(a)
    density = [m / v * scale for m, v in zip(masses, volumes)]
    return dict(cells=count, effective=math.fsum(masses)**2 / math.fsum(m*m for m in masses),
                across=radius/statistics.median(v**(1/3) for v in volumes),
                max_density=max(density), above=sum(d > threshold for d in density))


def cuts(coarse, fine, requested):
    """Nominal integer thresholds and exact ceilings of the shared upper floor."""
    require(type(requested) is int and requested >= KEEP, "unobserved low tail")
    n, m = coarse["side"], fine["side"]
    require(type(n) is int and type(m) is int and 0 < n < m and m % n == 0, "grid")
    q = m // n
    require(q & (q-1) == 0, "not dyadic")
    p, r = coarse["dm"], fine["dm"]
    require(all(math.isfinite(v) and v > 0 for v in (p, r)), "dm mass")
    require(math.isclose(p, r*q**3, rel_tol=1e-12), "inconsistent mass ratio")
    nominal = [requested, requested*q**3]
    floors = [Fraction(x)*i for x, i in zip((p, r), nominal)]
    strict = [math.ceil(max(floors) / Fraction(x)) for x in (p, r)]
    return dict(nominal=nominal, strict=strict, floors_msun_h=[float(x)*1e10 for x in floors],
                relative_offset=float(floors[1]/floors[0]-1))


def select(snapshot, lower, upper=None):
    """Select a complete half-open interval of the saved catalogue by DM count."""
    require(snapshot["retained_from"] == KEEP and type(lower) is int and lower >= KEEP,
            "incomplete catalogue")
    require(upper is None or (type(upper) is int and upper > lower), "empty window")
    rows = snapshot["hosts"]
    keys = [r["row"] for r in rows]
    require(len(set(keys)) == len(keys), "duplicate host")
    require(all(type(r["n"]) is int and r["n"] >= KEEP for r in rows), "invalid size")
    return [r for r in rows if r["n"] >= lower and (upper is None or r["n"] < upper)]


def tilings(centres):
    """Partition a periodic cube of width 100 at eight prescribed origins."""
    require(all(len(c) == 3 and all(0 <= x < 2*BOX for x in c) for c in centres),
            "unwrapped centre")
    tiles = []
    for origin in product((0., BOX/2), repeat=3):
        counts = [0]*8
        for c in centres:
            # Compare before subtraction to keep points immediately below
            # 25 or 75 on the intended side of each shifted boundary.
            index = sum((x < o or x >= o+BOX) << axis for axis, (x, o) in enumerate(zip(c, origin)))
            counts[index] += 1
        require(sum(counts) == len(centres), "tile inventory")
        tiles.append(counts)
    flat = sum(tiles, [])
    return dict(tiles=tiles, mean=len(centres)/8, low=min(flat), high=max(flat),
                at_least_20=sum(n >= 20 for n in flat))
