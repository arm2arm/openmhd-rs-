"""Audit accepted transfers against both owners and the two gravity kicks."""
import numpy as np
from frozen import check, centroids
from sample import peak, require


def dot(a, b):
    return np.sum(a*b, axis=-1)


def scatter(count, l, r, x):
    result = np.zeros((count,)+x.shape[1:])
    np.add.at(result, l, -x)
    np.add.at(result, r, x)
    return result


def centres(frame, l, r, image):
    """Match both independent oriented tetrahedral fans to periodic bisectors."""
    gas = frame["gas"]
    delta = gas[r, :3]-gas[l, :3]+image
    length = np.linalg.norm(delta, axis=1)
    require(np.all(length > 0), "collapsed face")
    unit = delta/length[:, None]
    area = np.zeros((2, len(l)))
    offset = np.zeros((2, len(l), 3))
    for k in range(len(gas)):
        triangles = frame["triangles"][frame["owner"] == k]
        # This fixture has no self images. Keep distinct periodic contacts.
        idx = np.flatnonzero((l == k) | (r == k))
        sign = np.where(l[idx] == k, 1, -1)
        normal = sign[:, None]*unit[idx]
        error = np.max(np.abs(triangles @ normal.T-length[idx]/2), axis=1)
        require(np.all(np.sum(error < 1e-10, axis=1) == 1), "missing or ambiguous bisector")
        match = np.argmin(error, axis=1)
        a, b, c = triangles.transpose(1, 0, 2)
        weight = dot(np.cross(b-a, c-a), normal[match])/2
        require(np.min(weight) >= -1e-15, "reversed triangle")
        pick = ((sign[match] < 0).astype(int), idx[match])
        np.add.at(area, pick, weight)
        np.add.at(offset, pick, weight[:, None]*triangles.mean(axis=1))
    require(np.all(area > 0), "unmatched face")
    check(area[0]-area[1], "two face areas")
    offset /= area[:, :, None]
    check(offset[0]-offset[1]-delta, "two face centres")
    c = centroids(frame)
    return gas[l, :3]+offset[0]-c[l], gas[r, :3]+offset[1]-c[r]


def transfers(lines, ids, tick, boost, equal):
    tag, step, size, total = next(lines).split()
    require(tag == "TRANSFERS" and int(step) == tick and int(size) > 0, "window")
    keys, values = [], []
    for _ in range(int(size)):
        tag, lo, hi, x, y, z, posts, *row = next(lines).split()
        require(tag == "FLOW" and lo < hi and len(row) == 6, "transfer record")
        keys.append((ids.index(lo), ids.index(hi), int(x), int(y), int(z), int(posts)))
        values.append(row)
    require(len({k[:5] for k in keys}) == len(keys), "duplicate exchange")
    l, r, *axes, counts = np.asarray(keys).T
    require(counts.sum() == int(total) and set(counts) == ({1} if equal else {1, 2}),
            "accepted face intervals")
    values = np.asarray(values, float)
    require(np.isfinite(values).all(), "nonfinite transfer")
    dv, u = values[:, 0], values[:, 1:]
    u[:, 4] += u[:, 0]*(boost @ boost)/2-u[:, 1:4] @ boost
    u[:, 1:4] -= u[:, :1]*boost
    return l, r, np.array(axes).T, dv, u, int(total)


def heat(g0, g1, difference):
    # Evaluate this update in isolation. No change propagates to the next step.
    pressure = g1[:, 7]+(2/3)*difference/g1[:, 6]
    ratio = pressure/g0[:, 7]*(g0[:, 8]/g0[:, 6]*g1[:, 6]/g1[:, 8])**(5/3)
    return dict(pressure=float(pressure.min()), entropy=float(ratio.min()),
                losses=int(np.sum(ratio < 1-1e-12)),
                shift=float(np.min(pressure-g1[:, 7])),
                max_change=peak(pressure-g1[:, 7]))


def audit(data, first, last, a, b, h, expected):
    l, r, image, dv, u, posts = data
    g0, g1 = first["gas"], last["gas"]
    n = len(g0)
    require(first["ids"] == last["ids"], "owner changed inside step")
    closure = check(g1[:, 6]-g0[:, 6]+scatter(n, l, r, dv), "cell sweep")
    m0, m1 = g0[:, 8], g1[:, 8]
    f0, f1 = a["w"] @ a["force"].T, b["w"] @ b["force"].T
    dp0 = m0[:, None]*f0*h/2
    dp1 = m1[:, None]*f1*h/2
    work = (dot(g0[:, 9:12]+dp0/2, f0)+dot(g1[:, 9:12]-dp1/2, f1))*h/2
    hydro = g1[:, 8:13]-g0[:, 8:13]
    hydro[:, 1:4] -= dp0+dp1
    hydro[:, 4] -= work
    replay = check(hydro-scatter(n, l, r, u), "all gas integrals")
    # e0 and e1 differ only in assignment, using a common mean potential.
    phi = (a["phi"]+b["phi"])/2
    e0, e1 = a["w"] @ phi, b["w"] @ phi
    e, m, f = (e0+e1)/2, (m0+m1)/2, (f0+f1)/2
    dx = centroids(last)-centroids(first)
    require(peak(dx) < 0.1, "ambiguous centroid winding")
    shape = m*(e1-e0)
    flux = u[:, 0]
    change = shape.sum()+flux @ (e[r]-e[l])
    check(change-phi @ (b["nodes"][0]-a["nodes"][0]), "potential product rule")
    check(work.sum()+change-expected, "gas work")
    before = centres(first, l, r, image)
    after = centres(last, l, r, image)
    left, right = [(x+y)/2 for x, y in zip(before, after, strict=True)]
    translation = float(np.sum(shape+m*dot(f, dx)))

    def split(rl, rr):
        d = m[:, None]*dx
        np.add.at(d, l, flux[:, None]*rl)
        np.add.at(d, r, -flux[:, None]*rr)
        velocity = float(np.sum(work-dot(f, d)))
        drop = float(flux @ (e[r]-e[l]+dot(f[l], rl)-dot(f[r], rr)))
        error = check(velocity+translation+drop-expected, "three gas terms")
        return dict(velocity=velocity, assignment=translation, drop=drop, error=error)

    def alternative(face):
        allocation = -shape.copy()
        np.add.at(allocation, l, flux*(e[l]-face))
        np.add.at(allocation, r, flux*(face-e[r]))
        check(allocation.sum()+change, "conservative face and geometry work")
        return heat(g0, g1, allocation-work)

    middle = (left-right)/2
    mean = (e[l]+e[r])/2
    extrapolated = mean-(dot(f[l], left)+dot(f[r], right))/2
    return dict(faces=len(l), posts=posts, replay=replay, closure=closure,
                residual=float(expected), centroid=split(left, right),
                midpoint=split(middle, -middle),
                native=heat(g0, g1, 0.), mean=alternative(mean),
                extrapolated=alternative(extrapolated))
