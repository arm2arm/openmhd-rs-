"""Independent area-weighted SVD and slope limiter audit on frozen cell means."""

import numpy as np

from m2c_localized_refinement import BACKGROUND, B_SCALE
from m2c_reduce_localized_refinement import DIVERGENCES, require
from m2c_shared_face_map import Stream
from oblique_wave import AMPLITUDE, GUIDE
from reference import polygons, wave_data
from run_case import originals


TOLERANCE = 2.e-11
TERMS = ("baseline", "cross", "residual", "total")


def evaluate(g, values):
    """Return all signed diagnostics plus the unlimited extrapolation."""
    x = g["cell"]
    l, r = g["left"], g["right"]
    n, m = len(x), len(l)
    fields = np.asarray(values)
    count = len(fields)
    require(fields.shape == (count, n, 3) and np.isfinite(fields).all(), "field inputs")
    cell = np.concatenate((l, r))
    neighbor = np.concatenate((r, l))
    image = np.concatenate((g["image"], -g["image"]))
    arms = np.concatenate((g["face"] - x[l], g["face"] - (x[r] + g["image"])))
    delta = x[neighbor] + image - x[cell]
    weight = np.sqrt(np.tile(g["area"], 2))
    order = np.argsort(cell, kind="stable")
    edge = np.searchsorted(cell[order], np.arange(n+1))
    trace = np.empty((n, count))
    unlimited = np.empty((2*m, count, 3))
    limited = np.empty_like(unlimited)
    # Group equal degrees to avoid padding the least-squares problems.
    for degree in np.unique(np.diff(edge)):
        owners = np.flatnonzero(np.diff(edge) == degree)
        ix = order[edge[owners, None] + np.arange(degree)]
        d = delta[ix] / np.cbrt(g["vol"][owners])[:, None, None]
        w = weight[ix, None]
        design = np.concatenate((w, w*d), axis=2)
        u, s, vh = np.linalg.svd(design, full_matrices=False)
        require(s.shape[1] == 4 and np.all(s[:, -1] > 1e-12*s[:, 0]), "SVD rank")
        inverse = (vh.transpose(0, 2, 1)/s[:, None, :]) @ u.transpose(0, 2, 1)
        slope = inverse[:, 1:] / np.cbrt(g["vol"][owners])[:, None, None]
        diff = (fields[:, neighbor[ix]] - fields[:, owners, None]).transpose(1, 2, 0, 3)
        grad = np.einsum("ijk,ikac->ijac", slope, w[..., None]*diff)
        trace[owners] = np.einsum("ijaj->ia", grad)
        inc = np.einsum("ijk,ikac->ijac", arms[ix], grad)
        lo = np.minimum(diff.min(axis=1, keepdims=True), 0.)
        hi = np.maximum(diff.max(axis=1, keepdims=True), 0.)
        ratio = np.ones_like(inc)
        np.divide(lo, inc, out=ratio, where=inc < 0.)
        np.divide(hi, inc, out=ratio, where=inc > 0.)
        alpha = np.minimum(ratio.min(axis=1, keepdims=True), 1.)
        require(np.all((0. <= alpha) & (alpha <= 1.)), "slope bounds")
        unlimited[ix] = inc
        limited[ix] = alpha*inc

    mid = .5*(fields[:, l] + fields[:, r]).transpose(1, 0, 2)

    def paired(b):
        flux = g["area"][:, None] * np.einsum("ij,iaj->ia", g["normal"], b)
        acc = np.zeros_like(trace)
        np.add.at(acc, l, flux)
        np.add.at(acc, r, -flux)
        return acc / g["vol"][:, None]

    face = paired(mid)
    clipped = paired(mid + .5*(limited[:m] + limited[m:]))
    free = paired(mid + .5*(unlimited[:m] + unlimited[m:]))
    return np.stack((trace.T, face.T, clipped.T, free.T), axis=-1)


def split(v, reference, observed, scale):
    def inner(a, b):
        return float(np.average(a*b, weights=v))
    delta = observed - reference
    row = dict(baseline=inner(reference, reference), cross=2*inner(reference, delta),
               residual=inner(delta, delta), total=inner(observed, observed))
    gap = abs(row["baseline"] + row["cross"] + row["residual"] - row["total"])
    require(gap <= TOLERANCE*scale**2, "squared decomposition")
    return row


def verify_signed(expected, actual, scale):
    require(expected.shape == actual.shape, "diagnostic shape")
    gap = float(np.max(np.abs(expected - actual))) / scale
    require(gap <= TOLERANCE, "signed diagnostics")
    return gap


def records(path, n, profile):
    stream = Stream(path / (profile + ".bin"))
    if profile == "quintic":
        stream.count()
        stream.array(1)
    else:
        for _ in range(3):
            stream.label()
        require(stream.count() == n**3, "cubic count")
    return stream.array(6*n**3).reshape(-1, 6)


def compare(root, family, n):
    mesh, groups = polygons(n, "seed1")
    if family == "wave":
        truth = GUIDE + wave_data(mesh, groups)[1]
        scale = AMPLITUDE
    else:
        truth = BACKGROUND + originals(family, n)[3]["average"]
        scale = B_SCALE
    labels = ("reference", "cubic", "quintic")
    native = [records(root / f"{family}-n{n}", n, name) for name in labels[1:]]
    measured = evaluate(mesh, [truth] + [r[:, :3] for r in native])
    gap = verify_signed(np.array([r[:, 3:] for r in native]), measured[1:, :, :3], scale)
    v = mesh["vol"]
    limiter = {label: split(v, d[:, 3], d[:, 2], scale) for label, d in zip(labels, measured)}
    fidelity = {
        label: {op: split(v, measured[0, :, j], d[:, j], scale)
                for j, op in enumerate(DIVERGENCES)}
        for label, d in zip(labels[1:], measured[1:])
    }
    return dict(max_scaled_gap=gap, limiter=limiter, fidelity=fidelity)


def change(first, second):
    if set(first) == set(TERMS):
        return {key: second[key]-first[key] for key in TERMS}
    return {key: change(first[key], second[key]) for key in first if key != "max_scaled_gap"}


def audit(root):
    summary = {}
    for family in ("xy", "xyz", "wave"):
        a, b = [compare(root, family, k) for k in (8, 16)]
        summary[family] = dict(n8=a, n16=b, difference=change(a, b))
    return summary
