"""Independent exact periodic face keys for the prescribed contact trajectory."""
from functools import lru_cache
from itertools import product
from math import gcd

UNIT = 1 << 22
CONTACT = 769/512  # time in units of H/4, exactly representable
AXES = ((1, 2), (2, 0), (0, 1))


def site(owner, epoch):
    """Integer coordinates in units of 2⁻²², at t = epoch H/4."""
    p = [(2, 7, 13)[owner//stride % 3]*(UNIT//16) for stride in (1, 3, 9)]
    if owner == 13 and epoch != CONTACT:
        p[0] += 512*epoch-769
    return tuple(p)


def clip(poly, a, b, c):
    """Intersect a convex polygon with a x + b y ≤ c in homogeneous coordinates."""
    out = []
    prev = poly[-1]
    d = a*prev[0]+b*prev[1]-c*prev[2]
    for v in poly:
        e = a*v[0]+b*v[1]-c*v[2]
        if e*d < 0:
            x, y, w = (d*q-e*p for p, q in zip(prev, v, strict=True))
            factor = gcd(x, y, w)*(1 if w > 0 else -1)
            out.append((x//factor, y//factor, w//factor))
        if e <= 0:
            out.append(v)
        prev, d = v, e
    return out


def positive_face(normal, length2, neighbours):
    # In the left generator's chart eliminate the dominant coordinate
    # on 2 n·x = |n|². Clip the remaining two coordinates against all
    # candidate bisectors. Integer signs distinguish contacts of zero area.
    k = max(range(3), key=lambda j: abs(normal[j]))
    i, j = AXES[k]
    sign = 1 if normal[k] > 0 else -1
    t = UNIT//2
    poly = [(-t, -t, 1), (t, -t, 1), (t, t, 1), (-t, t, 1)]
    for l2, _, v in neighbours:
        a = 2*sign*(normal[k]*v[i]-v[k]*normal[i])
        b = 2*sign*(normal[k]*v[j]-v[k]*normal[j])
        c = sign*(normal[k]*l2-v[k]*length2)
        poly = clip(poly, a, b, c)
        if len(poly) < 3:
            return False
    x, y, w = poly[0]
    for (r, s, t), (u, v, h) in zip(poly[1:], poly[2:]):
        if x*(s*h-t*v)-y*(r*h-t*u)+w*(r*v-s*u):
            return True
    return False


@lru_cache(maxsize=10)
def endpoints(epoch):
    if epoch != CONTACT and epoch not in range(9):
        raise ValueError("unregistered contact epoch")
    sites = [site(i, epoch) for i in range(27)]
    result = set()
    # The unperturbed product grid covers the box within sqrt(3)*3/16.
    # The displacement is below 1/1024, so every cell fits inside a ball
    # of radius 1/3 and only images separated by < 2/3 can cut a face.
    for i, p in enumerate(sites):
        neighbours = []
        for j, q in enumerate(sites):
            for image in product((-1, 0, 1), repeat=3):
                d = tuple(q[k]+UNIT*image[k]-p[k] for k in range(3))
                l2 = sum(v*v for v in d)
                if 0 < 9*l2 < 4*UNIT**2:
                    neighbours.append((l2, (i, j, *image), d))
        neighbours.sort()
        for l2, key, d in neighbours:
            if key[0] < key[1] and positive_face(d, l2, neighbours):
                result.add(key)
    return frozenset(result)
