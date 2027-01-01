"""Gas associated with ID-selected dark components and common large-scale spectra."""
from collections import Counter, defaultdict
import json
from math import fsum
from pathlib import Path
import sys

import h5py
import numpy as np
from scipy.spatial import cKDTree

from compare import arepo
from cosmic_groups import Neighbors, require
from judge import power, read as read_native
from lineage import FB, WIDTH, tracked, unpack
from match import SIDES, digest, read
from measure import ORIGINS, read_reference


def associate(positions, sites, mass, labels, dark_mass, minimum):
    """Both searches work in ascending original dark ID order."""
    n = len(positions)
    dark = Neighbors([(dark_mass, p) for p in positions.tolist()], WIDTH)
    require(np.array_equal(dark.labels, labels), "dark catalogue")
    require(sites.shape == (len(mass), 3) and np.isfinite(sites).all() and
            np.isfinite(mass).all() and np.all(mass > 0), "gas rows")
    neighbors = cKDTree(positions, boxsize=WIDTH).query_ball_point(sites, dark.link, workers=1)
    sizes = Counter(dark.labels)
    selected = sorted(k for k in sizes if sizes[k] >= minimum)
    bins = defaultdict(list)
    for p, candidates, m in zip(sites.tolist(), neighbors, mass.tolist(), strict=True):
        pairs = list(dark.near(p))
        require(sorted(i for _, i in pairs) == sorted(candidates), "periodic candidates")
        owner = min(pairs, default=(None, None))[1]
        def distance(i):
            delta = np.abs(positions[i]-p)
            return float(np.sum(np.minimum(delta, WIDTH-delta)**2)), i
        require(owner == min(candidates, key=distance, default=None), "gas owner")
        if owner is None:
            bins["outside"].append(m)
        else:
            group = dark.labels[owner]
            bins[group if sizes[group] >= minimum else "small"].append(m)

    def report(key):
        return dict(cells=len(bins[key]), gas=fsum(bins[key]))

    groups = []
    for k in selected:
        row = report(k)
        total = sizes[k]*dark_mass+row["gas"]
        groups.append(dict(row, leader=k+n+1, members=sizes[k], total=total,
                           fraction_over_cosmic=row["gas"]/total/FB))
    all_gas = fsum(mass)
    count = sum(map(len, bins.values()))
    error = fsum(fsum(v) for v in bins.values())/all_gas-1
    require(count == len(mass) and abs(error) <= 1e-12, "gas inventory")
    return dict(cut=minimum, link=dark.link, cells=count, gas=all_gas, error=error,
                below=report("small"), outside=report("outside"), groups=groups)


def spectra(gas, dark):
    result = {}
    for key, data in (("gas", [gas]), ("dark", [dark]), ("all", [gas, dark])):
        k, values = power(np.concatenate([v["place"] for v in data]),
                          np.concatenate([v["mass"] for v in data]), 128)
        keep = (k > 0) & (k < .4)
        require(keep.any() and np.isfinite(values[keep]).all() and
                np.all(values[keep] > 0), "shell power")
        result["k"] = k[keep].tolist()
        result[key] = values[keep].tolist()
    return result


def extract(code, side):
    donor = Path("donor")
    trajectory = read(donor/"result.json")
    end = trajectory["end"]
    plan = trajectory["plan"]
    require(plan["kind"] == code and end["index"] == 7 and side == end["side"], "donor")
    labels = unpack(end["mapping"], donor/"groups-7.gz")
    n = side**3
    if code == "native":
        path = donor/"box/a-0.4000.bin"
        raw = path.read_bytes()
        ids = Path(str(path)+".ids").read_bytes()
        start = (donor/"opening.bin").read_bytes()
        frame = trajectory["frames"][-1]
        require(digest(start) == ORIGINS[side] and digest(raw) == frame["state"] and
                digest(ids) == frame["ids"], "native state")
        a, dm, _ = tracked(start, raw, ids, n)
        data = read_native(path)
        sites = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)[:, :3]
        checksum = frame["state"]
    else:
        path = donor/"state.hdf5"
        checksum = digest(path.read_bytes())
        require(code == "ref" and checksum == plan["inputs"]["state.hdf5"], "reference state")
        a, dm, _ = read_reference(path, side)
        data = arepo(path)
        with h5py.File(path) as f:
            sites = f["PartType0/Coordinates"][:]
    gas, dark = data["gas"], data["dark"]
    require(a == data["a"] == end["a"] and len(sites) == n and
            np.all(dm[:, 0] == end["particle_mass"]), "identity")
    require(np.isfinite(gas["volume"]).all() and np.all(gas["volume"] > 0) and
            np.isfinite(gas["place"]).all(), "gas geometry")
    volume = fsum(gas["volume"])/WIDTH**3-1
    groups = associate(dm[:, 1:4] % WIDTH, sites % WIDTH, gas["mass"], labels,
                       end["particle_mass"], 64*(side//32)**3)
    share = groups["gas"]/(groups["gas"]+fsum(dm[:, 0]))/FB-1
    require(max(abs(share), abs(volume)) <= 1e-9, f"box inventory {share} {volume}")
    return dict(code=code, side=side, a=a, state=checksum, mapping=end["mapping"]["values_sha256"],
                relative_volume_error=volume, relative_baryon_error=share,
                inventory=groups, spectra=spectra(gas, dark))


def controls():
    pos = np.array([[.25, 0., 0.], [1.75, 0., 0.], [15., 0., 0.], [30., 0., 0.],
                    [10., 0., 0.], [20., 0., 0.], [38., 0., 0.], [42., 0., 0.]])
    points = np.array([[49., 0., 0.], [1., 0., 0.], [15., 5., 0.],
                       [15., 5.000001, 0.], [26., 0., 0.]])
    ans = associate(pos, points, np.array([1., 2., 4., 8., 16.]),
                    [0, 0, 2, 3, 2, 2, 6, 6], 1., 2)
    require([g["gas"] for g in ans["groups"]] == [3., 4., 0.] and
            ans["below"]["gas"] == 16. and ans["outside"]["gas"] == 8. and
            ans["error"] == 0., "allocation")
    return dict(passed=["periodic", "tie", "inclusive link", "outside",
                        "below cut", "gas-free group", "partition"])


if __name__ == "__main__":
    task, *args = sys.argv[1:]
    if task == "test":
        output = controls()
    else:
        output = extract(task, int(args[0]))
    blob = (json.dumps(output, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(blob)
    print("Verified", digest(blob))
