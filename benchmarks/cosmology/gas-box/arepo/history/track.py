"""Periodic dark matching and independent sphere measurements in judge.py units."""
import numpy as np
from judge import BOLTZMANN, IONIZED, WIDTH


def require(ok, label):
    if not ok:
        raise ValueError(label)


def away(delta):
    return (delta + WIDTH/2) % WIDTH - WIDTH/2


def distance(x, center):
    return np.sqrt((away(x-center)**2).sum(axis=-1))


def circular(x):
    phase = np.exp(2j*np.pi*x/WIDTH).mean(axis=0)
    require(np.all(abs(phase) > 1e-10), "undefined periodic centre")
    return (np.angle(phase)*WIDTH/(2*np.pi)) % WIDTH


def order(ids, first):
    require(ids.dtype.kind in "iu" and ids.ndim == 1, "ID type")
    rows = np.argsort(ids)
    require(np.array_equal(ids[rows], np.arange(first, first+len(ids))), "ID range or duplicates")
    return rows


def clocks(left, right, scheduled):
    """One-to-one outputs only. A hole cannot shift the subsequent pairings."""
    a, b, targets = [np.log(np.asarray(x)) for x in (left, right, scheduled)]
    for series in (a, b, targets):
        require(np.isfinite(series).all() and (np.diff(series) > 0).all(), "epoch order")
    results = []
    for t in targets:
        i, j = int(np.argmin(abs(a-t))), int(np.argmin(abs(b-t)))
        adjacent = min(np.min(abs(np.delete(a, i)-a[i])), np.min(abs(np.delete(b, j)-b[j])))
        require(max(abs(a[i]-t), abs(b[j]-t), abs(a[i]-b[j])) <= .005
                and i == np.argmin(abs(a-b[j])) and j == np.argmin(abs(b-a[i]))
                and 2*abs(a[i]-b[j]) < adjacent, "ambiguous or missing epoch")
        results.append(dict(i=i, j=j, a_left=np.exp(a[i]), a_right=np.exp(b[j]),
                            dlog=b[j]-a[i], fraction=abs(b[j]-a[i])/adjacent))
    require(len(results) == len(a) == len(b) and
            all(r["i"] == r["j"] == k for k, r in enumerate(results)), "output inventory")
    return results


def coherence(x, y):
    require(x.shape == y.shape and x.ndim == 3, "mesh shape")
    n = len(x)
    k = np.fft.fftfreq(n, 1/n)
    square = k[:, None, None]**2 + k[None, :, None]**2 + k[None, None, :]**2
    take = (square > 0) & (square < (n/8)**2)
    a = np.fft.fftn(x)[take]
    def corr(b):
        modes = np.fft.fftn(b)[take]
        return np.vdot(a, modes).real / (np.linalg.norm(a)*np.linalg.norm(modes))
    return dict(modes=int(take.sum()), cross=corr(y), translated=corr(np.roll(y, n//2, 0)))


def main_group(labels, final):
    """labels are in ascending AREPO ID order, final is a Boolean IC-row mask."""
    size = np.bincount(labels)
    overlap = np.bincount(labels[final], minlength=len(size))
    candidates = np.flatnonzero(overlap)
    rank = candidates[np.lexsort((candidates, -size[candidates], -overlap[candidates]))]
    group = rank[0]
    return int(group), dict(members=int(size[group]), rank=1+int((size > size[group]).sum()),
                            shared=int(overlap[group]), fraction=overlap[group]/final.sum(),
                            next_best=int(overlap[rank[1]]) if len(rank) > 1 else 0)


def adjacency(now, later):
    common = len(np.intersect1d(now, later))
    return dict(earlier=len(now), later=len(later), shared=common,
                earlier_share=common/len(now), later_share=common/len(later),
                half_smaller=2*common >= min(len(now), len(later)))


def nearest(left, right, target):
    """Resolved group centres, with the selected target in right."""
    if len(left) == 0:
        return None
    d = distance(left, right[target])
    ids = np.argsort(d)
    reverse = distance(right, left[ids[0]])
    return dict(index=int(ids[0]), gap=d[ids[0]],
                mutual=bool(reverse[target] == reverse.min() and
                            (reverse == reverse.min()).sum() == (d == d.min()).sum() == 1),
                second=int(ids[1]) if len(ids) > 1 else None,
                second_gap=d[ids[1]] if len(ids) > 1 else None)


def sphere(state, seed):
    """The original shrinking radii and 200-critical edge, starting from a group."""
    dark, gas, a = state["dark"], state["gas"], state["a"]
    center = seed.copy()
    for size in (2., 1., .7, .5, .35, .25):
        for _ in range(20):
            d = away(dark["place"]-center)
            near = (d*d).sum(axis=1) < size**2
            if not near.any():
                return None
            new = center + d[near].mean(axis=0)
            if np.array_equal(new, center):
                break
            center = new
    radii = np.concatenate([distance(x["place"], center) for x in (dark, gas)])
    sorted_rows = np.argsort(radii)
    mass = np.concatenate([x["mass"] for x in (dark, gas)])
    enclosed = np.cumsum(mass[sorted_rows])
    critical = 3*100.**2/(8*np.pi*43.0187083681447)*(.308 + .692*a**3)
    take = np.flatnonzero(enclosed / (4/3*np.pi*np.maximum(radii[sorted_rows], 1e-9)**3)
                          > 200*critical)
    if not len(take):
        return None
    i = take[-1]
    return dict(center=center.tolist(), r200_comoving=radii[sorted_rows[i]], m200=enclosed[i])


def thermal(state):
    gas = state["gas"]
    m = gas["mass"]
    heat = gas["energy"] - .5*(gas["momentum"]**2).sum(axis=1)/m
    temp = heat/m/state["a"]**2/(1.5*BOLTZMANN/IONIZED)
    dense = m/gas["volume"] >= 1000*m.sum()/WIDTH**3
    require(np.all(m > 0) and np.all(gas["volume"] > 0) and np.isfinite(temp).all(),
            "gas fields")
    return temp, dense


def budget(state, fields, center, radius):
    gas, dark = state["gas"], state["dark"]
    temp, dense = fields
    m = gas["mass"]
    r = distance(gas["place"], center)
    inside = r < radius
    total = m[inside].sum()
    def gas_sample(mask):
        mass = m[mask].sum()
        return dict(count=int(mask.sum()), mass=mass, share=mass/total if total else None,
                    kelvin=np.average(temp[mask], weights=m[mask]) if mass else None)
    members = distance(dark["place"], center) <= radius
    dm, mg = dark["mass"][members].sum(), m[r <= radius].sum()
    return dict(center=list(center), radius=radius, dark_count=int(members.sum()),
                dark=dm, gas=mg, mass=dm+mg, all=gas_sample(inside),
                dense=gas_sample(inside & dense), other=gas_sample(inside & ~dense))


def delta(left, right):
    def changes(x, y):
        return y/x - 1 if x is not None and x > 0 and y is not None else None
    result = {k: changes(left[k], right[k]) for k in ("dark", "gas", "mass")}
    t, u = left["all"]["kelvin"], right["all"]["kelvin"]
    result["kelvin"] = changes(t, u)
    within, weight, unmatched = {}, 0., 0.
    if t is not None and u is not None:
        for name in ("dense", "other"):
            a, b = left[name], right[name]
            m, n = a["share"], b["share"]
            x, y = a["kelvin"], b["kelvin"]
            if x is None or y is None:
                unmatched += n*(y or 0.)-m*(x or 0.)
            else:
                within[name] = (m+n)*(y-x)/2
                weight += (x+y)*(n-m)/2
        require(abs(sum(within.values())+weight+unmatched-(u-t)) <= 1e-6, "temperature sum")
        result["decomposition"] = dict(within=within, weights=weight, unmatched=unmatched)
    return result
