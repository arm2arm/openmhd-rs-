"""Common physical apertures about equal-mass dark particles in initial ID order."""
from math import fsum
import json
from pathlib import Path
import sys

import h5py
import numpy as np
from scipy.spatial import cKDTree

from compare import arepo
from cosmic_groups import require
from judge import read as read_native
from lineage import FB, WIDTH, away, tracked
from match import digest, edges, load, read
from measure import ORIGINS, read_reference

RADII = (50, 100, 200, 400, 800)


def centre(points):
    require(len(points) > 0, "empty centre")
    delta = away(points-points[0])
    require(np.max(np.ptp(delta, axis=0)) < WIDTH/2, "ambiguous group")
    return (points[0]+delta.mean(axis=0)) % WIDTH


def inventory(points, columns):
    wrapped = points % WIDTH
    tree = cKDTree(wrapped, boxsize=WIDTH)
    require(all(v.shape == (len(points),) and np.isfinite(v).all() for v in columns.values()),
            "invalid input columns")

    def measure(origin, a):
        distance2 = (away(wrapped-origin)**2).sum(axis=1)
        prior = np.zeros(len(points), bool)
        shells = {k: [] for k in columns}
        result = []
        for radius in RADII:
            comoving = radius/(1000*a)
            inside = distance2 <= comoving**2
            indices = tree.query_ball_point(origin, comoving, return_sorted=True, workers=1)
            require(np.array_equal(indices, np.flatnonzero(inside)), "periodic sphere")
            shell = inside & ~prior
            row = dict(count=int(inside.sum()), shell_count=int(shell.sum()))
            for k, values in columns.items():
                current = fsum(values[inside])
                partial = fsum(values[shell])
                shells[k].append(partial)
                require(abs(fsum(shells[k])-current) <= 1e-12*fsum(abs(values[inside])),
                        "shell conservation")
                row[k] = current
                row["shell_"+k] = partial
            result.append(row)
            prior = inside
        return result
    return measure


def combine(gas, dark):
    result = []
    for g, d in zip(gas, dark, strict=True):
        total = g["gas"]+d["dark"]
        result.append(dict(g, dark=d["dark"], shell_dark=d["shell_dark"],
                           particles=d["count"], shell_particles=d["shell_count"],
                           fraction=g["gas"]/total/FB if total else None,
                           specific_heat_energy=g["thermal"]/g["gas"] if g["gas"] else None))
    return result


def shared(left, right, c, f):
    ids = np.flatnonzero((left == c) & (right == f))
    require(2*len(ids) > max(np.sum(left == c), np.sum(right == f)), "not a majority")
    return ids


def reference_heat(mass, specific, expected_zeros):
    require(mass.shape == specific.shape and np.isfinite(specific).all() and
            np.all(specific >= 0) and np.count_nonzero(specific == 0) == expected_zeros,
            "reference thermal inventory")
    return mass*specific


def controls():
    origin = centre(np.array([[49.875, 0, 0], [.125, 0, 0]]))
    require(np.array_equal(origin, [0, 0, 0]), "wrapped centre")
    try:
        centre(np.array([[25., 0, 0], [0., 0, 0]]))
    except ValueError as exc:
        require(str(exc) == "ambiguous group", "centre guard")
    else:
        raise ValueError("ambiguous centre accepted")
    points = np.zeros((4, 3))
    points[:, 0] = [49.875, .125001, .5, 2.001]
    unit = np.ones(4)
    measure = inventory(points, dict(gas=unit, thermal=2*unit, debt=np.array([-2., 2., -3., 0.])))
    rows = measure(origin, .4)
    require([r["count"] for r in rows] == [1, 2, 3, 3, 3] and
            [r["shell_count"] for r in rows] == [1, 1, 1, 0, 0] and rows[1]["debt"] == 0.
            and rows[-1]["shell_debt"] == 0. and rows[-1]["debt"] == -3., "boundary or shell")
    require(measure(origin, .2)[0]["count"] == 2, "physical radius")
    dark = inventory(points, dict(dark=unit))
    empty = np.ones(3)*10
    require(combine(measure(empty, .4), dark(empty, .4))[0]["fraction"] is None and
            combine(measure(empty, .4), dark(origin, .4))[0]["fraction"] == 0., "empty sphere")
    ia = np.array([0, 0, 0, 3])
    ib = np.array([0, 0, 2, 2])
    require(shared(ia, ib, 0, 0).tolist() == [0, 1], "common rows")
    require(reference_heat(np.array([2., 3.]), np.array([0., 4.]), 1).tolist() == [0., 12.],
            "keep zero heat")
    for bad in (-1.e-13, np.nan, np.inf, 1.e-13):
        try:
            reference_heat(np.ones(1), np.array([bad]), 1)
        except ValueError as exc:
            require(str(exc) == "reference thermal inventory", "wrong rejection")
        else:
            raise ValueError("invalid or changed heat accepted")
    return dict(passed=["keep zero heat", "invalid heat", "changed zero count", "wrapping", "ambiguous centre", "boundary", "physical radius",
                        "signed shells", "empty sphere", "zero gas", "common IDs"])


def snapshot(code, side):
    donor = Path("donor")
    trajectory = read(donor/"result.json")
    primary = read("primary.json")
    require(trajectory == read(f"{code}-{side}.json") and primary["code"] == code and
            primary["side"] == side and primary["mapping"] ==
            trajectory["end"]["mapping"]["values_sha256"], "sample identity")
    n = side**3
    if code == "native":
        path = donor/"box/a-0.4000.bin"
        raw = path.read_bytes()
        start = (donor/"opening.bin").read_bytes()
        require(digest(start) == ORIGINS[side] and digest(raw) == primary["state"], "state")
        a, dm, _ = tracked(start, raw, Path(str(path)+".ids").read_bytes(), n)
        data = read_native(path)
        cells = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)
        sites = cells[:, :3]
    else:
        path = donor/"state.hdf5"
        require(code == "ref" and digest(path.read_bytes()) == primary["state"], "reference")
        a, dm, _ = read_reference(path, side)
        data = arepo(path)
        with h5py.File(path) as f:
            sites = f["PartType0/Coordinates"][:]
            specific = f["PartType0/InternalEnergy"][:]
    require(a == data["a"] == primary["a"] and len(sites) == n, "epoch")
    gas = data["gas"]
    mass = gas["mass"]
    require((mass > 0).all() and abs(fsum(mass)/primary["inventory"]["gas"]-1) < 1.e-12,
            "gas inventory")
    if code == "native":
        heat = (gas["energy"]-.5*(gas["momentum"]**2).sum(axis=1)/mass)/a**2
        require((heat > 0).all(), "native heat")
    else:
        audit = read("audit.json")
        require(audit["state"] == primary["state"] and audit["side"] == side and
                audit["direct_negative"] == 0, "thermal audit")
        heat = reference_heat(mass, specific, audit["direct_zero"])
    columns = dict(gas=mass, thermal=heat)
    if code == "native":
        columns["debt"] = cells[:, 10]/a**2
    return a, dm, dict(site=inventory(sites, columns), centre=inventory(gas["place"], columns))


def extract(code, side):
    a, dm, gas = snapshot(code, side)
    dark = inventory(dm[:, 1:4], dict(dark=dm[:, 0]))
    labels = {c: load(c, side)[1] for c in ("native", "ref")}
    pairs = read("gas-summary.json")["groups"]["64"]["nominal"]
    links, _ = edges(labels["ref"].tolist(), labels["native"].tolist(), 64*(side//32)**3)
    groups = []
    for pair in pairs:
        row = pair[str(side)]
        n, r = (row[c]["leader"] for c in ("native", "ref"))
        require(links[r] == n, "matched leaders")
        off = side**3+1
        members = shared(labels["native"], labels["ref"], n-off, r-off)
        own = np.flatnonzero(labels[code] == row[code]["leader"]-off)
        require(len(own) == row[code]["members"], "size")
        centres, profiles = {}, {}
        for name, ids in (("common", members), ("full", own)):
            point = centre(dm[ids, 1:4])
            centres[name] = point.tolist()
            particles = dark(point, a)
            for gas_name, measure in gas.items():
                profiles[name+"-"+gas_name] = combine(measure(point, a), particles)
        groups.append(dict(native=n, ref=r, shared=len(members), centres=centres,
                           id_sha256=digest((members+off).astype("<u4").tobytes()), profiles=profiles))
    require(len(groups) == len({row["native"] for row in groups}) == 8, "eight pairs")
    return dict(code=code, side=side, a=a, radii=RADII, groups=groups,
                state=read("primary.json")["state"])


if __name__ == "__main__":
    result = controls() if sys.argv[1:] == ["test"] else extract(sys.argv[1], int(sys.argv[2]))
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
