"""Two piecewise linear extensions of a shared polygon average."""

import math
import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import require


def incidence(left, right, face, start, end, cells):
    """Check boundary of boundary over integers, with no magnetic data."""
    require(np.all(start != end), "collapsed edge")
    keys = np.column_stack((np.minimum(start, end), np.maximum(start, end)))
    _, edge, count = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    require(np.all(count == 3), "expected three faces per Voronoi edge")
    signs = np.where(start < end, 1, -1)
    boundary = csr_matrix((signs, (face, edge.ravel())), shape=(len(left), len(count)))
    require(boundary.nnz == len(face), "repeated edge in one face")
    ids = np.arange(len(left))
    cells_to_faces = csr_matrix((np.repeat([1, -1], len(ids)), (np.r_[left, right], np.tile(ids, 2))),
                                shape=(cells, len(ids)))
    require((cells_to_faces @ boundary).count_nonzero() == 0, "oriented edge imbalance")
    return len(count)


def chart(mesh, groups):
    """Identify periodic vertices by their four defining real generators."""
    indices, starts, ends, weights = [], [], [], []
    for ix, d, _, area, _ in groups:
        points = mesh["face"][ix, None, :]+d
        indices.append(np.repeat(ix, points.shape[1]))
        start = np.arange(area.size).reshape(area.shape) + sum(len(p) for p in starts)
        starts.append(points.reshape(-1, 3))
        ends.append(np.roll(start, -1, axis=1).ravel())
        weights.append(area.ravel())
    face, a, end, area = map(np.concatenate, (indices, starts, ends, weights))
    tree = cKDTree(mesh["generators"] % 1., boxsize=1.)
    distance, owner = tree.query(a % 1., k=5)
    require(np.all(distance[:, 3]-distance[:, 0] < 1.e-12)
            and np.all(distance[:, 4]-distance[:, 3] > 1.e-12), "ambiguous defining sites")
    keys = np.sort(owner[:, :4], axis=1)
    for side in ("left", "right"):
        require(np.all((keys == mesh[side][face, None]).any(axis=1)), "vertex misses its face")
    _, first, vertex = np.unique(keys, axis=0, return_index=True, return_inverse=True)
    vertex = vertex.ravel()
    offset = a-a[first[vertex]]
    require(abs(offset-np.rint(offset)).max() < 1.e-12, "inconsistent periodic vertex")
    edges = incidence(mesh["left"], mesh["right"], face, vertex, vertex[end], len(mesh["vol"]))
    require(len(first)-edges+len(mesh["left"])-len(mesh["vol"]) == 0, "periodic Euler census")
    return dict(face=face, points=a, end=end, area=area, owners=keys, edges=edges, vertices=len(first))


def triangles(face, centers, points, end, area, boundary, trace):
    """Signed circulation around centre, first vertex, second vertex."""
    lengths = np.bincount(face, weights=area, minlength=len(trace))
    require((lengths > 0).all(), "incomplete face triangle fan")
    pair = boundary+boundary[end]
    center = 3.*trace - np.bincount(face, weights=area*pair)/lengths
    average = (center[face]+pair)/3.
    rebuilt = np.bincount(face, weights=area*average)/lengths
    require(abs(rebuilt-trace).max() <= 1.e-12*B_SCALE, "polygon potential average")
    dz = points[:, 2]-centers[face, 2]
    spoke = .5*(center[face]+boundary)*dz
    outside = .5*pair*(dz[end]-dz)
    return spoke+outside-spoke[end], outside


def reconstruct(mesh, fan, trace, values):
    face, area, end = fan["face"], fan["area"], fan["end"]
    p, center = fan["points"], mesh["face"]
    circulation, outside = triangles(face, center, p, end, area, values, trace)
    field = np.zeros_like(mesh["cell"])
    balance = np.zeros(len(field))
    midpoint = (center[face]+p+p[end])/3.
    flux = circulation + area*(mesh["normal"] @ BACKGROUND)[face]
    # The right cell centroid must be translated into the left face chart.
    for side, shift, sign in (("left", 0., 1.), ("right", mesh["image"][face], -1.)):
        owner = mesh[side][face]
        displacement = midpoint - (mesh["cell"][owner]+shift)
        np.add.at(field, owner, (sign*flux)[:, None]*displacement)
        np.add.at(balance, owner, sign*flux)
    field /= mesh["vol"][:, None]
    rate = balance/mesh["vol"]
    total = np.bincount(face, weights=circulation)
    perimeter = np.bincount(face, weights=outside)
    require(abs(total-perimeter).max() <= 1.e-12*B_SCALE, "internal spoke cancellation")
    return field, total, rate


def measure(mesh, fan, trace, samples, original):
    report, fluxes = {}, []
    boundary = samples[fan["owners"], 2].mean(axis=1)
    for label, values in (("sampled", boundary), ("zero", np.zeros_like(boundary))):
        b, flux, rate = reconstruct(mesh, fan, trace, values)
        error = float(abs(b-original).max())/B_SCALE
        closure = float(abs(rate).max())/B_SCALE
        rms = math.sqrt(math.fsum(mesh["vol"]*rate**2))
        mean = max(abs(math.fsum(mesh["vol"]*x)) for x in (b-BACKGROUND).T)/B_SCALE
        require(error <= 1.e-12 and closure <= 1.e-12 and mean <= 1.e-9, "field, flux or mean identity")
        report[label] = dict(scaled_field_gap=error, scaled_max_balance=closure, flux_balance_rms=rms,
                             scaled_mean_error=mean)
        fluxes.append(flux)
    delta = abs(fluxes[0]-fluxes[1])
    require(max(delta) > 1.e-12*B_SCALE, "trivial pair of face fluxes")
    return dict(vertices=fan["vertices"], edges=fan["edges"], faces=len(trace),
                triangles=len(fan["face"]), maximum_flux_change=float(max(delta)), **report)
