"""Measure fixed dark groups with two gas positions and two search radii."""
from collections import defaultdict
from itertools import product
import json
from math import fsum
from pathlib import Path
import sys

import h5py
import numpy as np
from scipy.spatial import cKDTree

from compare import arepo
from cosmic_groups import require
from judge import read as read_native
from lineage import FB, WIDTH, tracked, unpack
from match import digest, read
from measure import ORIGINS, read_reference


def images(dark, radius):
    # Explicitly place the images that can reach the box. Keep original IDs.
    points, indices = [], []
    for step in product((-1, 0, 1), repeat=3):
        q = dark+WIDTH*np.asarray(step)
        use = np.flatnonzero(((q >= -radius) & (q <= WIDTH+radius)).all(axis=1))
        points.append(q[use])
        indices.append(use)
    return cKDTree(np.concatenate(points)), np.concatenate(indices)


def owners(dark, points, radius):
    tree, ids = images(dark, radius)
    a = cKDTree(dark, boxsize=WIDTH).query_ball_point(points, radius, workers=1)
    b = tree.query_ball_point(points, radius, workers=1)
    for p, periodic, explicit in zip(points, a, b, strict=True):
        require(sorted(periodic) == sorted(ids[j] for j in explicit), "candidate list")
        if not periodic:
            yield None
            continue
        def nearest(i):
            d = dark[i]-p
            x = d-WIDTH*np.rint(d/WIDTH)
            return x@x, i
        def distance(j):
            x = tree.data[j]-p
            return x@x, ids[j]
        owner = min(periodic, key=nearest)
        require(owner == ids[min(explicit, key=distance)], "periodic owner")
        yield owner


def inventory(dark, points, mass, radius, labels, selected, offset):
    bins = defaultdict(list)
    for owner, m in zip(owners(dark, points, radius), mass.tolist(), strict=True):
        leader = None if owner is None else int(labels[owner])+offset
        bins[leader if leader in selected else ("outside" if owner is None else "below")].append(m)
    error = fsum(fsum(v) for v in bins.values())/fsum(mass)-1
    require(abs(error) <= 1e-12 and sum(map(len, bins.values())) == len(mass), "inventory")
    def record(k):
        return dict(cells=len(bins[k]), gas=fsum(bins[k]))
    rows = {}
    for leader, dm in selected.items():
        row = record(leader)
        rows[leader] = dict(row, fraction_over_cosmic=row["gas"]/(dm+row["gas"])/FB)
    return dict(groups=rows, outside=record("outside"), below=record("below"), error=error)


def measure(code, side):
    donor = Path("donor")
    trajectory = read(donor/"result.json")
    primary = read("primary.json")
    end = trajectory["end"]
    require(primary["mapping"] == end["mapping"]["values_sha256"] and
            primary["code"] == code and primary["side"] == end["side"] == side, "primary")
    labels = unpack(end["mapping"], donor/"groups-7.gz")
    n = side**3
    if code == "native":
        path = donor/"box/a-0.4000.bin"
        raw = path.read_bytes()
        start = (donor/"opening.bin").read_bytes()
        require(digest(start) == ORIGINS[side] and digest(raw) == primary["state"], "state")
        a, dm, _ = tracked(start, raw, Path(str(path)+".ids").read_bytes(), n)
        data = read_native(path)
        sites = np.frombuffer(raw, "<f8", 16*n, 48).reshape(n, 16)[:, :3]
    else:
        path = donor/"state.hdf5"
        require(code == "ref" and digest(path.read_bytes()) == primary["state"], "reference")
        a, dm, _ = read_reference(path, side)
        data = arepo(path)
        with h5py.File(path) as f:
            sites = f["PartType0/Coordinates"][:]
    require(a == end["a"] == primary["a"], "epoch")
    gas = data["gas"]
    original = primary["inventory"]
    selected = {v["leader"]: v["members"]*end["particle_mass"] for v in original["groups"]}
    cases = {}
    for name, points in (("site", sites), ("centre", gas["place"])):
        for scale in (1, 2):
            cases[f"{name}-{scale}"] = inventory(dm[:, 1:4] % WIDTH, points % WIDTH, gas["mass"],
                                                  scale*original["link"], labels, selected, n+1)
    control = cases["site-1"]
    for row in original["groups"]:
        for k, v in control["groups"][row["leader"]].items():
            require(row[k] == v, "baseline group")
    require(all(control[k] == original[k] for k in ("below", "outside", "error")), "baseline")
    return dict(code=code, side=side, state=primary["state"], cases=cases)


if __name__ == "__main__":
    result = measure(sys.argv[1], int(sys.argv[2]))
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
