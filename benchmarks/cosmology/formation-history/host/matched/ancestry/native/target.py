"""Find a reference epoch that can support both mass cuts on both grids."""
import json
import sys

from cosmic_groups import require
from lineage import Overlap, descendant, epoch, strict_floors
from measure import BUILD, ORIGINS, catalogue, load_map, read_reference

TIMES = {5: 1/4, 6: 1/3, 11: 1.}
SIDES = (32, 64)


def observe(k, side):
    require(k in (5, 6) and side in SIDES, "unexpected reference output")
    a, dark, order = read_reference("state.hdf5", side)
    epoch(a, TIMES[k])
    state = catalogue(a, dark[:, 1:4], side, order, float(dark[0, 0]))
    return dict(state, index=k, code=BUILD.decode())


def checked(k, openings):
    records, maps = zip(*(load_map(f"{k:03d}-{side}") for side in SIDES))
    epoch(records[0]["a"], records[1]["a"])
    for side, state, labels in zip(SIDES, records, maps, strict=True):
        epoch(state["a"], TIMES[k])
        require(state["index"] == k and state["code"] == BUILD.decode()
                and state["side"] == side and len(labels) == side**3, "wrong catalogue")
        opening = openings[str(side)]
        require(opening["origin"] == ORIGINS[side]
                and state["particle_mass"] == opening["particle_mass"], "wrong origin or mass")
    return records, maps


def target(k):
    require(k in (5, 6), "unregistered epoch")
    info, parent = load_map("initial")
    states, labels = checked(k, info["openings"])
    _, final = checked(11, info["openings"])
    present = Overlap(*labels, parent)
    late = Overlap(*final, parent)
    masses = [state["particle_mass"] for state in states]
    results = {}
    for count in (64, 100):
        results[count] = {}
        for rule, cuts in (("nominal", (count, count*8)), ("strict", strict_floors(count, *masses))):
            roster = present.selection(*cuts)
            endpoint = late.selection(*cuts)
            require(sum(map(sum, roster["selection_matrix"])) == 64**3
                    and len(endpoint["pairs"]) == {64: 34, 100: 29}[count], "census")
            matched = {(r["coarse_id"], r["fine_id"]) for r in endpoint["pairs"]}
            for pair in roster["pairs"]:
                destinations = []
                for i, size in enumerate(("coarse", "fine")):
                    leader = pair[size+"_id"]-SIDES[i]**3-1
                    dest = descendant(labels[i], leader, final[i])
                    require(dest["initial_count"] == pair[size+"_count"], "incorrect group")
                    destinations.append(dest)
                pair["z0"] = dict(destinations=destinations,
                                  same_pair=(tuple(d["leader"] for d in destinations) in matched
                                             if all(d["unique"] for d in destinations) else None))
            results[count][rule] = roster
    qualifies = all(r["pairs"] for group in results.values() for r in group.values())
    return dict(index=k, a=[s["a"] for s in states], selections=results, qualifies=qualifies)


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    result = {"observe": observe, "target": target}[command](*map(int, args))
    print(json.dumps(result, indent=2, allow_nan=False))
