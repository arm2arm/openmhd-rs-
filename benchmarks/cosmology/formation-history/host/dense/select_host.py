"""Audit dense gas membership prior to enabling any C3 source."""
from collections import defaultdict
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
from struct import iter_unpack, unpack_from
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from parent import COUNT, DARK_OFFSET, H, WIDTH, separation
from cosmic_groups import Neighbors, catalogue, point, require

THRESHOLD = 1.080066913079277e-22
MASS = 1.3271244e30/6.67430e-11/H
LENGTH = 1000.*3.085677581491367e19/H


def parent_name(z):
    return f"a-{1/(1+int(z)):.4f}.bin"


def ranking(host):
    return (-host["dense_mass"], -host["count"]["dark"], host["leader_dark_row"], host["a"])


def select(raw, prior):
    require(sha256(raw).hexdigest() == prior["sha256"], "parent digest")
    a, steps, repeats, released, ng, nd = unpack_from("<6d", raw)
    require(a == prior["a"] and steps == prior["parent_step"] and ng == nd == COUNT
            and len(raw) == DARK_OFFSET+COUNT*56, "parent header")
    frame = memoryview(raw)
    dark = [point(r[0], r[1:4], WIDTH) for r in iter_unpack("<7d", frame[DARK_OFFSET:])]
    gas, dense, volumes = [], [], []
    for i, r in enumerate(iter_unpack("<16d", frame[48:DARK_OFFSET])):
        require(r[8] == r[9] == 0 and r[15] > 0 and
                2*r[7]*r[3] > fsum(v*v for v in r[4:7]), "initial gas state")
        gas.append(point(r[3], r[:3], WIDTH))
        volumes.append(r[15])
        ratio = r[3]*MASS/(r[15]*(a*LENGTH)**3)/THRESHOLD
        if ratio > 1:
            dense.append(dict(gas=i, ratio=ratio, mass=r[3], position=r[:3]))
    require(abs(fsum(volumes)/WIDTH**3-1) < 1.e-9, "volume")
    require(len(dense) == prior["above"] and
            isclose(max(x["ratio"] for x in dense), prior["maximum"], rel_tol=1.e-12),
            "density scan")
    groups = catalogue(dict(gas=gas, dark=dark, stars=[], bh=[]), WIDTH)
    share = groups["all_rows"]["mass"]["gas"]/groups["all_rows"]["total"]
    require(abs(share/(.0482/.308)-1) < 1.e-9, "baryon share")
    index = Neighbors(dark, WIDTH)
    by_host = defaultdict(list)
    for row in dense:
        x = row["position"]
        _, near = min(index.near(x), default=(None, None))
        distance, owner = min((separation(x, p), j) for j, (_, p) in enumerate(dark))
        require(near == (owner if distance <= index.link else None), "independent gas assignment")
        lead = index.labels[near] if near is not None else None
        row.update(near=near, distance=distance, lead=lead)
        by_host[lead].append(row["mass"])
    candidates = []
    for host in groups["groups"]:
        leader = host["leader_dark_row"]
        if host["count"]["gas"] >= 41 and by_host[leader]:
            candidates.append(dict(**host, a=a, dense_mass=fsum(by_host[leader]),
                                   dense_count=len(by_host[leader])))
    result = dict(a=a, parent=prior["sha256"], parent_step=steps, parent_repeats=repeats,
                  parent_released=released, groups=groups, dense=dense, threshold_kg_m3=THRESHOLD,
                  candidates=sorted(candidates, key=ranking), volume=fsum(volumes), baryon_fraction=share)
    if candidates:
        host = result["candidates"][0]
        members = [i for i, k in enumerate(index.labels) if k == host["leader_dark_row"]]
        def radius(i):
            return sorted(separation(dark[i][1], dark[j][1]) for j in members if i != j)[39]
        size, anchor = min((radius(i), i) for i in members)
        result.update(host=host, dark_members=members, r40_mpc_h=size, anchor=anchor,
                      position=dark[anchor][1])
    return result


if __name__ == "__main__":
    name = parent_name(sys.argv[1])
    report = select(Path(name).read_bytes(), json.loads((HERE/"inventory.json").read_bytes())[name])
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
