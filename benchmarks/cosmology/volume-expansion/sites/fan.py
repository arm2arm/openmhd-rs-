"""Reconstruct the quadrature on the 27 periodic product cells from their planes."""
import functools
import itertools
import math


def require(ok, message):
    if not ok:
        raise ValueError(message)


def geometry(gas):
    """Return each generator and half gaps in its local chart, and its centroid."""
    require(len(gas) == 27, "expected 27 gas owners")
    result = []
    for i, g in enumerate(gas):
        require(g.get("id", i) == i and math.isfinite(g["mass"]) and g["mass"] > 0,
                "invalid owner or gas mass")
        edges, center = [], []
        for axis, stride in zip("xyz", (1, 3, 9)):
            j = i // stride % 3
            x = g[axis]
            lower = gas[i+stride*(2 if j == 0 else -1)][axis] - (j == 0)
            upper = gas[i+stride*(-2 if j == 2 else 1)][axis] + (j == 2)
            require(0 <= x < 1 and lower < x < upper and x == gas[j*stride][axis],
                    "unordered product planes")
            lo, hi = (lower-x)/2, (upper-x)/2
            edges.append((lo, hi))
            center.append(x+(lo+hi)/2)
            require(abs(center[-1]-g["c"+axis]) <= 1e-12, "wrong gas centroid")
        widths = [hi-lo for lo, hi in edges]
        require(abs(widths[0]-g["width"]) <= 1e-12 and
                abs(math.prod(widths)-g["volume"]) <= 1e-12, "wrong gas shape")
        result.append((edges, tuple(center)))
    return result


@functools.lru_cache(maxsize=3)
def rule(level):
    """Degree-two barycentric nodes, with depth-first AB--CD octasection."""
    require(type(level) is int and 0 <= level <= 2, "unknown fan level")
    if level == 0:
        s = 1/math.sqrt(5)
        return tuple(tuple((1-s)/4 + s*(i == j) for j in range(4)) for i in range(4))
    # Write each child vertex as the midpoint of two parent labels.
    children = ("AA AB AC AD", "BB AB BC BD", "CC AC BC CD", "DD AD BD CD",
                "AB CD AC AD", "AB CD AD BD", "AB CD BD BC", "AB CD BC AC")
    return tuple(tuple(sum(w*pair.count(label)/2 for w, pair in zip(q, child.split()))
                       for label in "ABCD")
                 for child in children for q in rule(level-1))


def fan(edges, i):
    """Generator, face centre, previous corner, next corner in outward order."""
    faces = []
    for axis, stride in enumerate((1, 3, 9)):
        j = i // stride % 3
        for sign in (-1, 1):
            peer = i + (((j+sign) % 3)-j)*stride
            faces.append((min(i, peer), max(i, peer), axis, sign))
    center = tuple((lo+hi)/2 for lo, hi in edges)
    for left, _, axis, sign in sorted(faces):
        u, v = (axis+1) % 3, (axis+2) % 3
        h = edges[axis][int(sign > 0)]
        face = list(center)
        face[axis] = h
        # The lower-ID owner sets the shared polygon's first corner.
        side = sign if left == i else -sign
        corners = []
        for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
            x = face.copy()
            x[u] = edges[u][a]
            x[v] = edges[v][b if side > 0 else 1-b]
            corners.append(tuple(x))
        if left != i:
            corners[1:] = corners[:0:-1]
        # All four face-centred triangles have a quarter of the face area.
        area = (edges[u][1]-edges[u][0])*(edges[v][1]-edges[v][0])
        for j, d in enumerate(corners):
            yield (tuple(face), corners[j-1], d), abs(h)*area/12


def parts(edges, i):
    triangles, volumes = zip(*fan(edges, i))
    total = math.fsum(volumes)
    require(min(volumes) > 0 and abs(total-math.prod(h-l for l, h in edges)) <= 1e-12,
            "incomplete volume fan")
    return triangles, tuple(v/total for v in volumes), tuple((l+h)/2 for l, h in edges)


def offsets(edges, level, i):
    tri, mass, center = parts(edges, i)
    nodes = rule(level)
    for (b, c, d), w in zip(tri, mass):
        for _, u, v, t in nodes:
            yield tuple(u*b[k]+v*c[k]+t*d[k]-center[k] for k in range(3)), w/len(nodes)


def sites(gas, level, i):
    """Yield (centroid-relative offset, weight) for one owner."""
    require(0 <= i < 27, "invalid owner index")
    yield from offsets(geometry(gas)[i][0], level, i)


def deposit(edges, level, i, center, n):
    grid = {}
    for offset, weight in offsets(edges, level, i):
        axes = []
        for x, dx in zip(center, offset):
            u = (x+dx)*n
            j = math.floor(u)
            r = u-j
            axes.append(((j % n, 1-r), ((j+1) % n, r)))
        for (x, a), (y, b), (z, c) in itertools.product(*axes):
            key = (x*n+y)*n+z
            grid[key] = grid.get(key, 0.) + weight*a*b*c
    return {k: v for k, v in grid.items() if v}


def vectorized(np, edges, level, i, center, n):
    # Limit temporaries to a single owner, at most 6144 sites.
    tri, mass, offset = parts(edges, i)
    q = np.asarray(rule(level))[:, 1:]
    positions = (q @ np.asarray(tri)).reshape(-1, 3)
    u = (positions-offset+center)*n
    lo = np.floor(u).astype(np.int64)
    frac = u-lo
    weights = np.repeat(np.asarray(mass)/len(q), len(q))
    grid = np.zeros(n**3)
    for corner in itertools.product((0, 1), repeat=3):
        x, y, z = ((lo+corner) % n).T
        w = weights*np.where(corner, frac, 1-frac).prod(axis=1)
        grid += np.bincount((x*n+y)*n+z, weights=w, minlength=grid.size)
    return {int(j): float(grid[j]) for j in np.flatnonzero(grid)}


def assignments(gas, original, level, retained, n, *, numpy=None):
    """Owner-ordered (current mass, sparse x-major CIC row) for the common PM grid."""
    require(type(n) is int and n >= 3 and type(retained) is bool, "invalid grid or policy")
    require(type(level) is int and 0 <= level <= 2, "unknown fan level")
    current = geometry(gas)
    source = geometry(original) if retained else current
    np = None
    if numpy is not False:
        try:
            import numpy as np
        except ImportError:
            if numpy is True:
                raise
    rows = []
    for i, ((_, center), (edges, _)) in enumerate(zip(current, source)):
        if np is None:
            row = deposit(edges, level, i, center, n)
        else:
            row = vectorized(np, edges, level, i, center, n)
        require(row and min(row.values()) > 0 and abs(math.fsum(row.values())-1) <= 1e-12,
                "unbalanced CIC row")
        rows.append((gas[i]["mass"], row))
    return rows
