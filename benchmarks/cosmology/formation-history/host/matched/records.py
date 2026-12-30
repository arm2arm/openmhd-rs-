"""Decode the two immutable C2 parents and the C3 direct synthetic UV endpoints."""
from hashlib import sha256
from math import fsum, isfinite
from struct import calcsize, iter_unpack, pack, unpack_from

from cosmic_groups import point, require

WIDTH = 50.
H = .678
MASS = 1.3271244e30 / 6.67430e-11 / H
LENGTH = 1000. * 3.085677581491367e19 / H
THRESHOLD = 1.080066913079277e-22
UV_SOURCE = "9f183e1c26bde9713de1dfcef21ff089ef6c7e16"
ANCHORS = {32: 13041, 64: 126830}
PARENTS = {
    32: "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf",
    64: "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8",
}
ENDPOINTS = {
    32: "78636b6f68677b2af6d6141c2e679fcf29257fbfb4f041eaa09f68be9e591648",
    64: "bae35777c866364e99825961b7b53c5b59d3bcbf20915ef3536cdc61db9103d1",
}


def check(condition, observed, expected, tolerance=1e-12):
    require(observed == expected or abs(observed-expected) <= tolerance*abs(expected), condition)


class Pages:
    def __init__(self, data):
        self.data = memoryview(data)
        self.key = sha256(self.data[:2016]).digest()
        require(len(data) >= 2048 and self.key == data[2016:2048], "bad header")
        self.cursor = 2048
        self.digests = {}

    def read(self, label, pattern, groups):
        stride = calcsize(pattern)
        digest = sha256()
        for size in groups:
            for i in range(0, size, 256):
                first = self.cursor
                last = first + stride * min(size-i, 256)
                block = self.data[first:last]
                page = sha256(self.key + pack("<Q", first))
                page.update(block)
                require(page.digest() == self.data[last:last+32], "bad data page")
                self.cursor = last+32
                digest.update(block)
                yield from iter_unpack(pattern, block)
        self.digests[label] = digest.hexdigest()


def c3(raw, side, expected):
    n = side**3
    stream = Pages(raw)
    require(raw[:32] == pack("<8sQdd", b"C3part03", 2, .001, 8.), "particle clock")
    receipt = expected["radiation"].split()
    require(receipt[:5] == ["C3UV1", "synthetic-v1", "dark-through-onset", "0.05", "0.005"]
            and raw[32:72] == b"C3rad001"+bytes.fromhex(receipt[6]), "radiation")
    s = memoryview(raw)[72:2016]
    require(unpack_from("<8sddQ8sdd", s) ==
            (b"C3k08v01", .202, 245., ANCHORS[side], b"C3wind01", .25, 2.), "sink and wind")
    config = unpack_from("<13d2Q", s, 56)
    require(config[3:5] == (2./side, .3) and config[9:11] == (H, .1)
            and config[-2:] == (2*side, 4) and int.from_bytes(s[176:208], "little") == 17,
            "source configuration")
    check("length", config[12], LENGTH)
    check("mass", config[11], MASS)
    ranks, gas, dark, stars = unpack_from("<4Q", s, 208)
    require((ranks, gas, dark, stars) == (8, n, n, expected["stars"]), "catalogue shape")
    state = unpack_from("<11d3Q", s, 240)
    require(all(map(isfinite, state)) and state[:3] == (.205, .2, THRESHOLD)
            and state[5] == WIDTH and state[-3:-1] == (2, expected["steps"]), "state")
    active, *orbit = unpack_from("<Q9d", s, 352+17*16)
    require(active == 1 and all(map(isfinite, orbit)), "active seed")
    check("sink mass", orbit[6], expected["bh"])
    bodies = {"bh": [point(orbit[6], tuple(orbit[:3]), WIDTH)], "stars": [], "dark": [], "gas": []}
    # Each rank owns an integer number of complete 256-row pages here.
    for r in stream.read("gas", "<15d", [n//ranks]*ranks):
        require(all(map(isfinite, r)) and r[-1] >= 0, "source gas")
        bodies["gas"].append(cell(.205, r[:3], r[3], r[7:10], r[4], r[6]))
    for r in stream.read("dark", "<7d", [n//ranks]*ranks):
        require(all(map(isfinite, r)), "dark")
        bodies["dark"].append(point(r[0], r[1:4], WIDTH))
    names = set()
    sizes = [len(range(i, stars, ranks)) for i in range(ranks)]
    for r in stream.read("stars", "<3Q11d", sizes):
        require(all(map(isfinite, r)) and 2*n <= r[0] < 2*n+stars and r[1] < n
                and 0 < r[2] <= expected["steps"] and .2 < r[3] <= .205, "star")
        names.add(r[0])
        bodies["stars"].append(point(r[5], r[8:11], WIDTH))
    require(len(names) == stars and stream.cursor == len(raw) and stream.digests == expected["rows"],
            "species digests or extent")
    return bodies, dict(steps=expected["steps"], row_sha256=stream.digests, star_ids=sorted(names))


def cell(a, position, mass, momentum, energy, volume):
    point(mass, position, WIDTH)
    heat = energy - .5*fsum(v*v for v in momentum)/mass
    require(volume > 0 and heat > 0 and isfinite(heat), "gas volume or heat")
    ratio = (mass/volume)*(MASS/(a*LENGTH)**3)/THRESHOLD
    return mass, position, ratio, volume, heat


def c2(raw, side):
    n = side**3
    head = unpack_from("<6d", raw)
    steps = {32: 237, 64: 446}[side]
    require(len(raw) == 48+184*n and head[:3] == (.2, steps, 0.) and head[-2:] == (n, n),
            "opening counts or epoch")
    bodies = {"bh": [], "stars": [], "gas": [], "dark": []}
    frame = memoryview(raw)
    for r in iter_unpack("<16d", frame[48:48+128*n]):
        require(all(map(isfinite, r)) and r[8] == r[9] == 0., "opening gas")
        bodies["gas"].append(cell(.2, r[:3], r[3], r[4:7], r[7], r[15]))
    for r in iter_unpack("<7d", frame[48+128*n:]):
        require(all(map(isfinite, r)), "opening dark")
        bodies["dark"].append(point(r[0], r[1:4], WIDTH))
    return bodies, dict(steps=steps)


def decode(raw, side, opening, cases):
    label = "low-direct" if side == 32 else "direct"
    case = cases[label]
    v, plan = case["volume"], case["plan"]
    require(case["passed"] and case["run"]["status"] == "finished"
            and plan["revision"] == UV_SOURCE and plan["case"] == label and plan["ranks"] == 8
            and plan["parent.bin"]["sha256"] == PARENTS[side]
            and v["checkpoint"] == ENDPOINTS[side] and v["threshold_kg_m3"] == THRESHOLD,
            "case archive")
    digest = sha256(raw).hexdigest()
    require(digest == (PARENTS if opening else ENDPOINTS)[side], "snapshot identity")
    bodies, info = c2(raw, side) if opening else c3(raw, side, v)
    total = {k: fsum(r[0] for r in rows) for k, rows in bodies.items()}
    baryons = fsum(total[k] for k in ("gas", "stars", "bh"))
    volume = fsum(r[3] for r in bodies["gas"])
    check("baryons", baryons, v["initial_baryons"], 1e-9)
    check("volume", volume, WIDTH**3, 1e-9)
    check("cosmic fraction", baryons/(total["dark"]+baryons), .0482/.308, 1e-9)
    if not opening:
        check("thermal", fsum(r[4] for r in bodies["gas"]), v["thermal"])
        check("stellar", total["stars"], v["stellar"])
        check("gas", total["gas"], v["gas"])
        dense = [r[0] for r in bodies["gas"] if r[2] > 1.]
        require(len(dense) == v["dense_cells"], "dense sites")
        check("dense mass", fsum(dense), v["dense_gas_mass"])
    dm = sha256()
    for m, _ in bodies["dark"]:
        dm.update(pack("<d", m))
    m0 = bodies["dark"][0][0]
    require(all(m == m0 for m, _ in bodies["dark"]), "nonuniform DM")
    info.update(side=side, a=.2 if opening else .205, sha256=digest, total_mass=total,
                dm=m0, dark_masses_sha256=dm.hexdigest(), volume_error=volume/WIDTH**3-1,
                baryon_error=baryons/v["initial_baryons"]-1,
                source_job=case["run"]["name"]+"."+str(case["run"]["run_number"]))
    return bodies, info
