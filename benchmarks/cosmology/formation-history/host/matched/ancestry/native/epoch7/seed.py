"""Dark membership around a fixed location and subsequent destinations."""
import json
from pathlib import Path
import sys

import numpy as np

from cosmic_groups import require
from lineage import Overlap, descendant, epoch, strict_floors, tracked
from match import PARENT, SIDES, digest, load, read
from measure import BUILD, ORIGINS, catalogue, load_map

ARCHIVE = {
    32: "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf",
    64: "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8",
}


def extract(side):
    donor = Path("donor")
    report = read(donor/"result.json")
    require(report["plan"]["kind"] == "native" and report["plan"]["side"] == side and
            report["restart_equal"], "completed trajectory")
    start = (donor/"opening.bin").read_bytes()
    state = (donor/"box/a-0.2000.bin").read_bytes()
    ids = (donor/"box/a-0.2000.bin.ids").read_bytes()
    frame, = [f for f in report["frames"] if f["a"] == .2]
    require(digest(start) == ORIGINS[side] and digest(state) == frame["state"] and
            digest(ids) == frame["ids"], "frame binding")
    a, dm, order = tracked(start, state, ids, side**3)
    seed = read("z4.json")
    require(a == seed["a"] == .2 and seed["anchor"] == 126830 and
            seed["parent"] == ARCHIVE[64], "source location")
    result = catalogue(a, dm[:, 1:4], side, order, float(dm[0, 0]), seed["position"])
    return dict(result, state=digest(state), ids=digest(ids), historical=ARCHIVE[side],
                byte_identical=digest(state) == ARCHIVE[side], position=seed["position"])


def overlap(a, b, i, j):
    shared = int(np.sum((a == i) & (b == j)))
    n, m = int(np.sum(a == i)), int(np.sum(b == j))
    return dict(native=n, reference=m, shared=shared, reciprocal_majority=2*shared > max(n, m))


def follow():
    info, parent = load_map("initial")
    require(info["mapping"]["sha256"] == PARENT, "original children")
    masses = [info["openings"][str(s)]["particle_mass"] for s in SIDES]
    grids, leads = {}, {}
    across = {}
    for code in ("native", "ref"):
        paths = []
        grids[code] = [[], []]
        leads[code] = [[], []]
        for s, m in zip(SIDES, masses, strict=True):
            record, early = load_map(("seed-" if code == "native" else "004-")+str(s))
            last, late = load(code, s)
            epoch(.2, record["a"])
            require(record["particle_mass"] == m == last["particle_mass"] and
                    record["side"] == s, "matched sample")
            if code == "ref":
                require(record["index"] == 4 and record["code"] == BUILD.decode(), "reference 004")
            else:
                trajectory = read(f"native-{s}.json")
                frame, = [f for f in trajectory["frames"] if f["a"] == .2]
                require(record["state"] == frame["state"] and record["ids"] == frame["ids"],
                        "native z4 frame")
            anchor = record["anchor"]
            offset = s**3+1
            leader = anchor["leader"]-offset
            require(0 <= anchor["id"]-offset < s**3 and early[anchor["id"]-offset] == leader and
                    anchor["members"] == (offset+np.flatnonzero(early == leader)).tolist(),
                    "anchor members")
            destination = descendant(early, leader, late)
            paths.append(destination)
            grids[code][0].append(early)
            grids[code][1].append(late)
            leads[code][0].append(leader)
            leads[code][1].append(destination["leader"]-offset)
        start, end = [Overlap(*maps, parent).pair(*ids)
                      for maps, ids in zip(grids[code], leads[code], strict=True)]
        if code == "ref":
            require(start == read("joined.json")["004"]["source_location"], "reference pair")
        def qualifies(c, f):
            return all(p["unique"] for p in paths) and end["reciprocal_majority"] and (
                end["coarse_count"] >= c and end["fine_count"] >= f)
        cuts = {k: dict(nominal=qualifies(k, 8*k), strict=qualifies(*strict_floors(k, *masses)))
                for k in (64, 100)}
        across[code] = dict(start=start, destinations=paths, end=end, selected=cuts)
    common = {}
    for index, key in enumerate(("start", "end")):
        common[key] = [overlap(grids["native"][index][i], grids["ref"][index][i],
                               leads["native"][index][i], leads["ref"][index][i]) for i in (0, 1)]
    return dict(cross_resolution=across, cross_code=common)


if __name__ == "__main__":
    result = extract(int(sys.argv[1])) if len(sys.argv) > 1 else follow()
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
