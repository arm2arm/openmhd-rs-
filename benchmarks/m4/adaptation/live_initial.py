"""Independent periodic Voronoi quadrature of the nonlinear 4³ initial gas."""
from functools import cache
from itertools import product
from math import atan2, cos, fsum, sin, tau

from verify_owners import require


def dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def cross(a, b):
    return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])


def subtract(a, b):
    return tuple(x-y for x, y in zip(a, b))


def clip(faces, normal, bound):
    """Clip the cell about its own generator, retaining the new cap."""
    kept, cap = [], {}
    for polygon in faces:
        out = []
        p = polygon[-1]
        a = dot(p, normal)-bound
        for q in polygon:
            b = dot(q, normal)-bound
            if (a <= 0) != (b <= 0):
                edge = tuple(sorted((p, q)))
                if edge not in cap:
                    cap[edge] = tuple(x + a/(a-b)*(y-x) for x, y in zip(p, q))
                out.append(cap[edge])
            if b <= 0:
                out.append(q)
            p, a = q, b
        if len(out) >= 3:
            kept.append(out)
    if len(cap) >= 3:
        center = tuple(fsum(col)/len(cap) for col in zip(*cap.values()))
        u = subtract(next(iter(cap.values())), center)
        v = cross(normal, u)

        def angle(p):
            x = subtract(p, center)
            return atan2(dot(x, v), dot(x, u))

        kept.append(sorted(cap.values(), key=angle))
    return kept


def polyhedron(site, generators):
    # Self images bound the cell by the side-one cube. The registered
    # jitter keeps its vertices well within radius 1/2. Test that bound
    # after clipping, so a farther periodic image cannot cut the result.
    faces = []
    for axis, sign in product(range(3), (-.5, .5)):
        face = []
        for u, v in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)):
            xyz = [u, v]
            xyz.insert(axis, sign)
            face.append(tuple(xyz))
        faces.append(face)
    nearby = []
    for other in generators:
        if other == site:
            continue
        for shift in product((-1, 0, 1), repeat=3):
            n = tuple(q-p+d for p, q, d in zip(site, other, shift))
            if dot(n, n) <= 1:
                nearby.append((dot(n, n), n))
    radius2 = .75
    for distance2, n in sorted(nearby):
        if distance2 > 4*radius2:
            break
        faces = clip(faces, n, distance2/2)
        radius2 = max(dot(x, x) for face in faces for x in face)
    require(radius2 < .25, "periodic image coverage")
    return faces


def cell(site, generators):
    faces = polyhedron(site, generators)
    parts = []
    for face in faces:
        a = face[0]
        for b, c in zip(face[1:], face[2:]):
            vol = abs(dot(a, cross(b, c)))/6
            parts.append((vol, *(vol*(x+y+z)/4 for x, y, z in zip(a, b, c))))
    volume, *moments = map(fsum, zip(*parts))
    return volume, tuple(x+y/volume for x, y in zip(site, moments))


@cache
def initial():
    points = [tuple(((i//4**k) % 4+.5)/4 + .027*sin(123.456*(i+1)+34.567*k)
                    for k in range(3)) for i in range(64)]
    rows = []
    for site in points:
        volume, center = cell(site, points)
        p = [tau*x for x in center]
        density = 1+.68*sin(p[0])+.16*cos(p[1])+.08*sin(p[2])
        velocity = [.08*sin(p[(k+1) % 3])+.04*sin(p[k]) for k in range(3)]
        energy = 1/(5/3-1)+.5*(density*dot(velocity, velocity)+.125**2+.0625**2+.25**2)
        mass = volume*density
        rows.append((volume, mass, *(mass*x for x in velocity), volume*energy))
    volume, *totals = map(fsum, zip(*rows))
    require(abs(volume-1) < 1e-12, "initial volume")
    return totals
