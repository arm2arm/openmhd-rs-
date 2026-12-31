"""Identify the pre-registered host in a source-free C2 snapshot."""
from collections import Counter
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
from struct import iter_unpack, unpack_from
import sys

sys.path.insert(0, str(Path.cwd()/"scripts"))
from cosmic_groups import Neighbors, catalogue, point, require

DIGEST = "2c06052f2a92e7350a767e565e02210d35fc66601ad74a5db898772a2d4b7e24"
WIDTH = 50.
H = .678
COUNT = 64**3
DARK_OFFSET = 48+128*COUNT


def separation(p, q):
    delta = (abs(u-v) for u, v in zip(p, q))
    return fsum(min(x, WIDTH-x)**2 for x in delta)**.5


def match(bodies, initial=None):
    """Match by dark identities. The source branch never permutes them."""
    index = Neighbors(bodies["dark"], WIDTH)
    sample = range(COUNT) if initial is None else initial
    weights = Counter(index.labels[i] for i in sample)
    lead = min(weights, key=lambda i: (-weights[i], i))
    members = [i for i, k in enumerate(index.labels) if k == lead]
    return lead, members, weights[lead]


def select(raw):
    require(sha256(raw).hexdigest() == DIGEST, "wrong C2 file")
    a, step, repeated, released, ng, nd = unpack_from("<6d", raw)
    require(a == .5 and ng == nd == COUNT and len(raw) == DARK_OFFSET+56*COUNT, "C2 header")
    frame = memoryview(raw)
    gas, dark, volumes, peak = [], [], [], 0.
    for q in iter_unpack("<16d", frame[48:DARK_OFFSET]):
        require(all(map(isfinite, q)) and q[3] > 0 and q[8] == q[9] == 0 and q[15] > 0
                and q[7] > .5*fsum(t*t for t in q[4:7])/q[3], "gas")
        gas.append(point(q[3], q[:3], WIDTH))
        volumes.append(q[15])
        peak = max(peak, q[3]/q[15])
    for q in iter_unpack("<7d", frame[DARK_OFFSET:]):
        require(all(map(isfinite, q)), "non-finite dark row")
        dark.append(point(q[0], q[1:4], WIDTH))
    bodies = dict(gas=gas, dark=dark, stars=[], bh=[])
    groups = catalogue(bodies, WIDTH)
    baryons = groups["all_rows"]["mass"]["gas"]
    share = baryons/groups["all_rows"]["total"]
    require(abs(share/(.0482/.308)-1) < 1.e-9 and abs(fsum(volumes)/WIDTH**3-1) < 1.e-9,
            "baryon or volume closure")
    lead, members, n = match(bodies)
    host = next(g for g in groups["groups"] if g["leader_dark_row"] == lead)
    require(n == len(members) == host["count"]["dark"] and n >= 64 and
            host["count"]["gas"] >= 41, "resolved dark halo with gas")

    def neighbour(i):
        # Exclude self by identity even when two coordinates coincide.
        return sorted(separation(dark[i][1], dark[j][1]) for j in members if i != j)[39]
    radius, anchor = min((neighbour(i), i) for i in members)
    return dict(parent=DIGEST, a=a, parent_step=step, parent_repeats=repeated,
                parent_released=released, volume=fsum(volumes), baryon_fraction=share,
                peak_density_kg_m3=peak*1.e10*1.98847e30*H**2/(a*3.085677581491367e22)**3,
                groups=groups, host=host, dark_members=members,
                anchor=anchor, position=dark[anchor][1], r40_mpc_h=radius)


if __name__ == "__main__":
    print(json.dumps(select(Path(sys.argv[1]).read_bytes()), sort_keys=True,
                     indent=2, allow_nan=False))
