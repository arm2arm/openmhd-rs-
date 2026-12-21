"""Independent cubic curl using the B01 periodic tiling and degree-three cubature."""
from fractions import Fraction as F
from itertools import combinations_with_replacement, product
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"moving_modes"))
import modes as m
from certified_fans import PeriodicCover, geometry, triangle_areas
from donor import accumulate
from modes import limit, require

ABS = m.screen.ABSOLUTE
INDEX = tuple(zip(*combinations_with_replacement(range(3), 3)))


def central_fan(poly, normal):
    """Use rational area ratios in the most nearly face-on projection."""
    k = int(np.argmax(abs(normal)))
    arms = [geometry.sub(p, poly[0]) for p in poly]
    pairs = list(zip(arms, arms[1:]+arms[:1]))
    a = [geometry.cross(d, e)[k] for d, e in pairs]
    require(sum(a)*normal[k] > 0, "oriented exact polygon")
    center = tuple(p + sum(w*(d[i]+e[i]) for w, (d, e) in zip(a, pairs))/(3*sum(a))
                   for i, p in enumerate(poly[0]))
    arms = [geometry.sub(p, center) for p in poly]
    exact = [geometry.cross(d, e) for d, e in zip(arms, arms[1:]+arms[:1])]
    require(all(v[k]*normal[k] > 0 for v in exact), "oriented exact wedges")
    return center, arms, [.5*math.hypot(*map(float, v)) for v in exact]


def restore(position, turns, left, right, images, counts, vertices, normal, indices, center, d, area):
    """Rebuild the thin faces in the same certified periodic cover as the original observer."""
    sites = {i: tuple(map(F, map(float, p))) for i, p in enumerate(position)}
    winding = {i: tuple(map(int, row)) for i, row in enumerate(turns)}
    original = dict(enumerate(product([F(2*i+1, 16) for i in range(8)], repeat=3)))
    shift = tuple(x+w-y for x, w, y in zip(sites[0], winding[0], original[0]))
    cover = PeriodicCover(8, sites, original=original, winding=winding, translation=shift)
    cache = {}
    ends = np.cumsum(counts)
    for i in indices:
        owner = int(left[i])
        if owner not in cache:
            cache[owner] = cover.polygons(owner)[0], cover.planes(owner)
        polygons, planes = cache[owner]
        poly = polygons[int(right[i]), tuple(map(int, images[i]))]
        span = slice(ends[i]-counts[i], ends[i])
        # Certify the oriented vertex words up to cyclic permutation. All
        # subsequent wedges for this face use the exact polygon's own order.
        triangle_areas(poly, vertices[span], planes, cover.width)
        center[i], d[span], area[span] = central_fan(poly, normal[i])


def cubics(x):
    i, j, k = INDEX
    return x[:, i]*x[:, j]*x[:, k]


def moments(face, d, e, fraction):
    """Integrate monomials about each face centroid on the triangles (0,d,e)."""
    fraction_by_face = np.bincount(face, weights=fraction)

    def average(values):
        return accumulate(face, fraction[:, None]*values, len(fraction_by_face))

    limit(fraction_by_face-1., "triangle partition", ABS)
    limit(average((d+e)/3.), "triangle centroid", ABS)
    second = sum(np.einsum("ni,nj->nij", x, x) for x in (d, e, d+e))/12.
    third = (2.*cubics(d)+2.*cubics(e)+cubics(d+e))/30.
    return average(second.reshape(-1, 9)).reshape(-1, 3, 3), average(third)


def assemble(position, offset, volume, generator, boost, left, right, image, counts, vertices, *, turns):
    """Import a single static epoch. Keep every incidence, including sub-ulp wedges."""
    require(len(position) == 512 and np.all(volume > 0.), "B01 domain")
    fan = m.surface(position, left, right, image, counts, vertices, turns)
    prior_area, prior_face, n, _ = m.face_observer(
        position, volume, left, right, image, counts, vertices, turns, fan)
    arm = position[right]-position[left]+image
    normal = arm/m.norm(arm)[:, None]
    face = fan.face
    next_vertex = np.arange(len(vertices))+1
    next_vertex[np.cumsum(counts)-1] -= counts
    center = fan.centroid.copy()
    d = vertices-center[face]
    tri = .5*m.product(normal[face], np.cross(d, d[next_vertex]))
    cutoff = np.sqrt(np.finfo(float).eps)*np.cbrt(volume[left])**2
    indices = np.unique(face[tri <= cutoff[face]])
    if len(indices):
        restore(position, turns, left, right, image, counts, vertices, normal,
                indices, center, d, tri)
    require(np.all(tri > 0), "positive oriented fan")
    area = accumulate(face, tri, len(left))
    mesh = dict(vol=volume, cell=position+offset, area=area, face=position[left]+center,
                normal=normal, left=left, right=right, image=image)
    leak = m.product(d, normal[face])
    d -= leak[:, None]*normal[face]
    fan_data = face, d, d[next_vertex], tri/area[face]
    cov, third = moments(*fan_data)
    directed = normal*area[:, None]
    closure = accumulate(left, directed, len(volume))-accumulate(right, directed, len(volume))
    checks = dict(slivers=n, certified=len(indices), minimum_area=float(min(area)),
                  centroid=limit(mesh["face"]-prior_face, "centroid replay", ABS),
                  area=limit(area-prior_area, "area replay", ABS),
                  normal_leak=limit(leak, "edge planarity", ABS),
                  closure=limit(closure/volume[:, None], "periodic closure", ABS))
    return mesh, cov, third, fan_data, checks


def basis(x):
    return np.column_stack((np.ones(len(x)), x, m.screen.products(x), cubics(x)))


def fit(points, i, h):
    """A 2.5-width support in these boxes contains at most one image per site."""
    radius = 2.5*h
    require(0 < radius < .5, "unique periodic lift")
    dx = points-points[i]
    dx -= np.rint(dx)
    q = m.product(dx, dx)/radius**2
    gap = float(min(abs(q-1.)))
    require(gap > 1e-12, "ambiguous metric support")
    keep = q < 1.
    weight = (1.-q[keep])**2
    design = weight[:, None]*basis(dx[keep]/h)
    scale = np.linalg.norm(design, axis=0)
    require(np.all(scale > 0), "missing polynomial terms")
    u, s, vt = np.linalg.svd(design/scale, full_matrices=False)
    require(len(s) == 20 and s[0] < 1e8*s[-1], "cubic rank or condition")
    inverse = ((vt.T/s) @ u.T)/scale[:, None]
    error = limit(inverse @ design-np.eye(20), "cubic reproduction")
    return keep, inverse*weight, (len(weight), float(s[0]/s[-1]), gap, error)


def quadrature(arm, d, e, scale):
    """Degree-three rule independent of the moment formulas used by Rust."""
    total = -27.*basis((arm+(d+e)/3.)/scale)
    for x in (d+e, 3.*d+e, d+3.*e):
        total += 25.*basis((arm+x/5.)/scale)
    return total/48.


def recover(mesh, fan_data, fields):
    """Fit multiple vector potentials together, with one shared average per face."""
    data = np.column_stack(fields)
    h = np.cbrt(mesh["vol"])
    coeff = np.empty((len(h), 20, data.shape[1]))
    stats = []
    for i, width in enumerate(h):
        keep, inverse, row = fit(mesh["cell"], i, width)
        coeff[i] = inverse @ (data[keep]-data[i])
        coeff[i, 0] += data[i]
        stats.append(row)
    counts, condition, gap, error = zip(*stats)
    face, d, e, fraction = fan_data
    left, right = mesh["left"], mesh["right"]
    trace = np.zeros((len(left), data.shape[1]))
    for owner, image in ((left, 0), (right, mesh["image"])):
        arm = mesh["face"]-mesh["cell"][owner]-image
        phi = quadrature(arm[face], d, e, h[owner[face], None])
        mean = accumulate(face, phi*fraction[:, None], len(left))
        trace += .5*np.einsum("ni,nij->nj", mean, coeff[owner])
    flux = np.cross((mesh["area"][:, None]*mesh["normal"])[:, None, :],
                    trace.reshape(len(left), -1, 3)).reshape(trace.shape)
    paired = accumulate(left, flux, len(h))-accumulate(right, flux, len(h))
    checks = dict(samples=[min(counts), max(counts)], condition=max(condition),
                  gap=min(gap), polynomial=max(error),
                  exchange=limit(paired.sum(axis=0), "paired flux", ABS))
    return np.split(paired/mesh["vol"][:, None], len(fields), axis=1), checks
