"""Identify the contiguous AREPO branch and its late sphere membership changes."""
import json
from pathlib import Path
import sys

import h5py
import numpy as np

from history import (HERE, N, adjacency, arepo, associate, compare_spheres, digest, distance,
                     labels, main_group, order, read, require, roster, thermal)


def read_dark(path):
    with h5py.File(path) as f:
        dark = f["PartType1"]
        ids = dark["ParticleIDs"][:]
        xyz = dark["Coordinates"][:]
    return ids, xyz


def backward(root, rows, series):
    selected, chain = None, {}
    final = np.zeros(N, bool)
    final[np.asarray(rows["initial"]["arepo_final_ids"])-N-1] = True
    for key, old in sorted(rows["epochs"].items(), reverse=True):
        file = series[int(key)]
        ids, x = read_dark(file)
        groups = labels(x)
        target = final.copy() if selected is None else np.zeros(N, bool)
        if selected is not None:
            target[selected.astype(int)-N-1] = True
        label, data = main_group(groups[order(ids, N+1)], target)
        current = ids[groups == label]
        data.update(digest=roster(current), same=roster(current) == old["arepo_main"]["digest"],
                    from_final=int(final[current.astype(int)-N-1].sum()))
        if selected is not None:
            common = np.intersect1d(current, selected)
            data["adjacent"] = adjacency(current, selected)
            data["common_ids"] = common.tolist()
            require(len(common) == data["shared"], "adjacent intersection")
        data["accepted"] = (data["members"] >= 100 and data["shared"] > data["next_best"]
                            and (selected is None or data["adjacent"]["half_smaller"]))
        chain[key] = data
        if not data["accepted"]:
            break
        if not data["same"]:
            a = rows["times"][int(key)]["a_left"]
            states = [read(root/"opus-box-24caf2695"/"collapsing-64"/f"a-{a:.4f}.bin"), arepo(file)]
            spheres, association = associate(states, ids, groups, final, label, data, None)
            data["association"] = association
            if spheres:
                data["apertures"] = compare_spheres(states, [thermal(s) for s in states], spheres)
        selected = current
    return chain


def zones(path, row):
    ids, x = read_dark(path)
    x = x[order(ids, N+1)]
    host = row["apertures"]
    native, mid = host["native"]["arepo"], host["midpoint"]["arepo"]
    radius, center = native["radius"], native["center"]
    r = distance(x, center)
    outside = (r > radius).astype(int)
    shared = np.searchsorted([mid["radius"], 2*mid["radius"]], distance(x, mid["center"]))
    require((outside == 0).sum() == native["dark_count"], "sphere census")
    require((shared == 0).sum() == mid["dark_count"] and
            (shared <= 1).sum() == host["double"]["arepo"]["dark_count"], "shell census")
    return outside, shared, r


def transitions(root, rows, series):
    old, new = (rows["epochs"][j] for j in ("010", "011"))
    a, b, r = zones(series[10], old)
    c, d, s = zones(series[11], new)
    native = np.bincount(2*a+c, minlength=4).reshape(2, 2)
    shared = np.bincount(3*b+d, minlength=9).reshape(3, 3)
    require(np.array_equal(np.flatnonzero(c == 0)+N+1, rows["initial"]["arepo_final_ids"]), "final IDs")
    counts = {name: [row["apertures"]["native"][name]["dark_count"] for row in (old, new)]
              for name in ("ours", "arepo")}
    require(counts["arepo"][1]-counts["arepo"][0] == native[1, 0]-native[0, 1], "native budget")
    xyz = read(root/"opus-box-24caf2695/collapsing-64/a-0.0156.bin")["dark"]["place"]
    x0 = np.asarray(rows["initial"]["patch"]["center"])
    result = dict(native=native.tolist(), shared=shared.tolist(), counts=counts)
    for k, mask in (("entrants", (a == 1) & (c == 0)), ("exits", (a == 0) & (c == 1))):
        ids = np.flatnonzero(mask)+N+1
        dr = distance(xyz[mask], x0)
        changes = [[int(i), *pos, initial, before, after] for i, pos, initial, before, after
                   in zip(ids, xyz[mask], dr, r[mask], s[mask])]
        result[k] = dict(count=int(mask.sum()), digest=roster(ids), rows=changes,
                         initial_r50=np.median(dr) if len(dr) else None,
                         initial_r90=np.quantile(dr, .9) if len(dr) else None)
    for label, row in (("010", old), ("011", new)):
        budget = row["apertures"]["gaps"]["dark"]
        numbers = {k: round(v/row["dark_mass"]) for k, v in budget.items()}
        for k, num in numbers.items():
            require(abs(budget[k]/row["dark_mass"]-num) < 1e-8, "integer ledger")
        require(numbers["radius"]+numbers["centring"]+numbers["shared"] == numbers["native"], "counts")
        result[label] = numbers
    return result


def review(root):
    manifest = json.loads((HERE/"provenance.json").read_bytes())
    for name, h in manifest["archive"].items():
        require(digest((root/name).read_bytes()) == h, "archive "+name)
    rows = json.loads((HERE/"rows.json").read_bytes())
    series = [root/f"arepo-check/arepo-64/output/snap_{i:03}.hdf5" for i in range(12)]
    return dict(branch=backward(root, rows, series), changes=transitions(root, rows, series))


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), indent=1, allow_nan=False))
