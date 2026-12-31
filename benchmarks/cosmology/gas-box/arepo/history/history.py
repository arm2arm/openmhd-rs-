"""Read the unrefined 64³ pair. See PROTOCOL.md for the matching limitations."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import h5py
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE))
from compare import arepo, halo, read
from judge import mesh
from track import (WIDTH, adjacency, away, budget, circular, clocks, coherence,
                   delta, distance, main_group, nearest, order, require, sphere, thermal)

SIDE = 64
N = SIDE**3
NAMES = ("ours", "arepo")


def digest(raw):
    return sha256(raw).hexdigest()


def roster(ids):
    return digest(np.sort(ids).astype("<u4").tobytes())


def check_header(file, ic=False):
    h = file["Header"].attrs
    a = float(h["Time"])
    fields = {"BoxSize": WIDTH, "Omega0": .308, "OmegaLambda": .692, "HubbleParam": .678,
              "OmegaB" if ic else "OmegaBaryon": .0482, "Redshift": 1/a-1,
              "NumFilesPerSnapshot": 1, "Flag_DoublePrecision": 1}
    if not ic:
        require(h["Git_commit"] == b"351aa8111a32e2e7433866bf8367ab7eba155d39", "AREPO build")
        fields.update(UnitLength_in_cm=3.085678e24, UnitMass_in_g=1.989e43, UnitVelocity_in_cm_per_s=1e5)
    for k, expected in fields.items():
        require(np.isclose(h[k], expected, rtol=1e-12, atol=1e-12), k)
    for name in ("NumPart_ThisFile", "NumPart_Total"):
        require(np.array_equal(h[name], [N, N, 0, 0, 0, 0]), name)
    return a


def differences(left, right):
    dr = distance(left, right)
    return dict(median=np.median(dr), rms=np.mean(dr**2)**.5, max=dr.max())


def initial(ours, theirs):
    raw = np.fromfile(ours, "<f8")
    a = raw[0]
    require(a == 1/64 and raw[1] == 0 and np.all(raw[4:6] == N), "initial binary")
    gas = raw[6:6+16*N].reshape(N, 16)
    dark = raw[6+16*N:].reshape(N, 7)
    v = gas[:, 4:7]/gas[:, 3:4]
    heat = (gas[:, 7]/gas[:, 3]-.5*(v*v).sum(1))/a**2
    fields = {}
    with h5py.File(theirs) as f:
        require(check_header(f, True) == a, "IC epoch")
        for i, (x, mass, u) in enumerate(((gas[:, :3], gas[:, 3], v), (dark[:, 1:4], dark[:, 0], dark[:, 4:7]))):
            part = f[f"PartType{i}"]
            idx = order(part["ParticleIDs"][:], 1+i*N)
            expected = dict(Coordinates=x, Masses=mass, Velocities=u/a**1.5)
            if i == 0:
                expected["InternalEnergy"] = heat
            for key, value in expected.items():
                actual = part[key][:][idx]
                fields[f"{i}/{key}"] = abs(actual-value).max()
                require(np.allclose(actual, value, rtol=1e-12, atol=1e-12), "IC "+key)
            if i == 1:
                wrong = differences(x, np.roll(part["Coordinates"][:][idx], 1, axis=0))
    offset = abs(away(dark[:, 1:4]-gas[:, :3])-WIDTH/(2*SIDE)).max()
    require(offset < 1e-12, "gas site shift")
    return dict(a=a, max_abs=fields, shifted_one=wrong, site_offset_error=offset,
                dark_mass=dark[0, 0]), dark[:, 1:4]


def labels(x):
    pairs = cKDTree(x % WIDTH, boxsize=WIDTH).query_pairs(.2*WIDTH/SIDE, output_type="ndarray")
    return connected_components(coo_matrix((np.ones(len(pairs), bool), pairs.T), (N, N)), False)[1]


def groups(x, group):
    many = np.bincount(group)
    take = np.flatnonzero(many >= 100)
    centers = np.array([circular(x[group == g]) for g in take])
    return take, centers


def group_data(state, group, label, seed, ids):
    mask = group == label
    count = int(mask.sum())
    selected = np.flatnonzero(mask) if ids is None else ids[mask]
    return dict(seed=seed.tolist(), members=count, rank=1+int((np.bincount(group) > count).sum()),
                digest=roster(selected), velocity=(state["dark"]["velocity"][mask].mean(0)/state["a"]).tolist())


def cohort(positions):
    center = circular(positions)
    r = distance(positions, center)
    return dict(center=center.tolist(), r50=np.median(r), r90=np.quantile(r, .9), rmax=r.max())


def ids_and_shift(path):
    with h5py.File(path) as f:
        check_header(f)
        gas = f["PartType0"]
        order(gas["ParticleIDs"][:], 1)
        ids = f["PartType1/ParticleIDs"][:]
        order(ids, N+1)
        apart = away(gas["CenterOfMass"][:]-gas["Coordinates"][:])
        shift = np.median(apart, 0)
        shift += away(apart-shift).mean(0)
        return ids, shift.tolist()


def spheres(states, groups_info, anchor):
    spheres = [sphere(s, np.array(g["seed"]))
               for s, g in zip(states, groups_info)]
    if not all(spheres):
        return None, dict(reason="no sphere")
    check = {}
    if anchor:
        for name, old, found in zip(NAMES, anchor, spheres):
            check[name] = dict(seed_gap=distance(np.array(old["center"]), found["center"]),
                               seed_radius=found["r200_comoving"])
        spheres = anchor
    gap = distance(np.asarray(spheres[0]["center"]), spheres[1]["center"])
    smaller = min(h["r200_comoving"] for h in spheres)
    return spheres, dict(gap=gap, smaller=smaller, final_seed_check=check)


def pair(states, fields, centers, radii):
    a, b = [budget(s, t, c, r) for s, t, c, r in zip(states, fields, centers, radii)]
    return dict(ours=a, arepo=b, delta=delta(a, b))


def compare_spheres(states, fields, spheres):
    centers = [np.array(h["center"]) for h in spheres]
    radii = [h["r200_comoving"] for h in spheres]
    common = min(radii)
    mid = centers[0] + away(centers[1]-centers[0])/2
    results = dict(native=pair(states, fields, centers, radii),
                   matched=pair(states, fields, centers, [common]*2))
    for k, ratio in (("half", .5), ("midpoint", 1.), ("double", 2.)):
        results[k] = pair(states, fields, [mid]*2, [common*ratio]*2)
    for key, h in zip(NAMES, spheres):
        require(abs(results["native"][key]["mass"]/h["m200"]-1) < 1e-11, "native mass")
    gap = {}
    for key in ("dark", "gas", "mass"):
        native, each, shared, wide = [results[r]["arepo"][key]-results[r]["ours"][key]
                                      for r in ("native", "matched", "midpoint", "double")]
        gap[key] = dict(native=native, radius=native-each, centring=each-shared,
                        shared=shared, shell=wide-shared)
    results["gaps"] = gap
    return results


def check_final(states, rows):
    old = json.loads((BASE/"rows/apertures-64.json").read_bytes())
    registered = json.loads((BASE/"rows/arepo-64.json").read_bytes())
    require(old["checks"] == registered["checks"], "original limits")
    for name, state in zip(NAMES, states):
        require(halo(state) == registered[name]["halo"], "native anchor")
        for kind in old["apertures"]:
            prior = old["apertures"][kind][name]
            found = rows[kind][name]
            for key in ("mass", "gas", "dark", "radius"):
                require(found[key] == prior[key], "changed aperture "+key)
            for k in ("dense", "other", "all"):
                require(found[k]["kelvin"] == prior["halo"][k]["kelvin"], "changed temperatures")
    return old["checks"]


def associate(states, ids, group, last, dominant, members, anchor):
    pos = [s["dark"]["place"] for s in states]
    selected = group == dominant
    if selected.sum() < 100:
        return None, dict(reason="unresolved AREPO group")
    ours = labels(pos[0])
    left, right = groups(pos[0], ours), groups(pos[1], group)
    idx = int(np.flatnonzero(right[0] == dominant)[0])
    match = nearest(left[1], right[1], idx)
    if match is None:
        return None, dict(reason="no resolved OpenMHD group")
    i = match["index"]
    other = match["second"]
    if other is not None:
        match["second_size"] = int((ours == left[0][other]).sum())
    groups_info = [group_data(states[0], ours, left[0][i], left[1][i], None),
                   group_data(states[1], group, dominant, right[1][idx], ids)]
    found, result = spheres(states, groups_info, anchor)
    speed = np.linalg.norm(np.subtract(*[d["velocity"] for d in groups_info]))
    data = dict(match=match, groups=dict(zip(NAMES, groups_info)), velocity_gap=speed,
                spheres=found, separation=result)
    ok = bool(found and match["mutual"] and members["shared"] > members["next_best"]
              and result["gap"] < result["smaller"])
    data["resolved"] = ok
    if not ok:
        data["reason"] = "ambiguous group or centre"
    if found:
        center, radius = found[1]["center"], found[1]["r200_comoving"]
        mask = distance(pos[1], center) <= radius
        data["arepo_sphere"] = dict(members=int(mask.sum()), digest=roster(ids[mask]),
                                    from_final=int(last[ids[mask].astype(int)-N-1].sum()))
    return found if ok else None, data


def record(states, ids, last, later, anchor, shift):
    left, right = states
    dx = [s["dark"]["place"] for s in states]
    one_mass = [np.unique(s["dark"]["mass"]) for s in states]
    require(all(len(m) == 1 for m in one_mass), "dark masses")
    require(np.isclose(*[m[0] for m in one_mass], rtol=1e-12), "mass unit")
    rows = ids.astype(int)-N-1
    group = labels(dx[1])
    winner, main = main_group(group[order(ids, N+1)], last)
    chosen = ids[group == winner]
    main["digest"] = roster(chosen)
    if later is not None:
        main["next_epoch"] = adjacency(chosen, later)
    fields = [thermal(s) for s in states]
    patch = cohort(dx[1][last[rows]])
    objects = dict(cohort=patch, arepo_main=main, steps=left["steps"],
                   sorts=left["steps"]//64, gas_shift=shift, dark_mass=one_mass[0][0],
                   phase=coherence(*[mesh(s["dark"]["place"], s["dark"]["mass"], SIDE)
                                     for s in states]))
    if left["steps"] < 64:
        objects["id_check"] = dict(by_id=differences(dx[0][rows], dx[1]),
                                   shifted=differences(dx[0][(rows+1) % N], dx[1]),
                                   raw_rows=differences(dx[0], dx[1]))
    for key, radius in (("box", WIDTH), ("fixed1", 1.), ("fixed2", 2.)):
        objects[key] = pair(states, fields, [np.asarray(patch["center"])]*2, [radius]*2)
    found, objects["association"] = associate(states, ids, group, last, winner, main, anchor)
    if found:
        objects["apertures"] = compare_spheres(states, fields, found)
    return objects, chosen


def review(root):
    manifest = json.loads((HERE/"provenance.json").read_bytes())
    for name, h in manifest["archive"].items():
        require(digest((root/name).read_bytes()) == h, "archive "+name)
    box = root/"opus-box-24caf2695/collapsing-64"
    theirs = root/"arepo-check/arepo-64"
    for name in ("epochs.txt", "param.txt"):
        require((BASE/name).read_bytes() == (theirs/name).read_bytes(), "settings "+name)
    start, x0 = initial(box/"a-0.0156.bin", theirs/"ics.hdf5")
    targets = np.loadtxt(BASE/"epochs.txt")[:, 0]
    ours = [box/f"a-{a:.4f}.bin" for a in targets]
    other = [theirs/"output"/f"snap_{j:03}.hdf5" for j in range(len(targets))]
    a = [np.fromfile(p, "<f8", 1)[0] for p in ours]
    b = []
    for path in other:
        with h5py.File(path) as f:
            b.append(check_header(f))
    times = clocks(a, b, targets)
    for t, u, v in zip(times, a, b):
        t.update(a_left=float(u), a_right=float(v))
    result = dict(initial=start, times=times, epochs={})
    later = None
    for j in reversed(range(len(targets))):
        print(j, file=sys.stderr, flush=True)
        states = read(ours[j]), arepo(other[j])
        require(all(len(s[k]["mass"]) == N for s in states for k in ("gas", "dark")), "size")
        ids, shift = ids_and_shift(other[j])
        anchor = None
        if later is None:
            anchor = [halo(s) for s in states]
            mask = distance(states[1]["dark"]["place"], anchor[1]["center"]) <= anchor[1]["r200_comoving"]
            final = ids[mask]
            last = np.zeros(N, bool)
            last[final.astype(int)-N-1] = True
            start.update(arepo_final_ids=np.sort(final).tolist(), count=int(mask.sum()),
                         digest=roster(final), patch=cohort(x0[last]))
        row, later = record(states, ids, last, later, anchor, shift)
        if anchor:
            result["checks"] = check_final(states, row["apertures"])
        result["epochs"][f"{j:03}"] = row
    return result


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=1, allow_nan=False))
