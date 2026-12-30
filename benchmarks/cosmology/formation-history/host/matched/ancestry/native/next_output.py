"""One fixed follow-up to the earlier empty high-mass reference cuts."""
import json
from pathlib import Path
import sys

from cosmic_groups import require
from lineage import epoch
from measure import BUILD, ORIGINS, catalogue, compare, load_map, read_reference


def observe(side):
    require(side in (32, 64), "resolution")
    a, dark, order = read_reference("state.hdf5", side)
    epoch(a, .4)
    state = catalogue(a, dark[:, 1:4], side, order, float(dark[0, 0]))
    return dict(state, index=7, code=BUILD.decode())


def project(side):
    costs = json.loads(Path(f"cost-{side}.json").read_bytes())
    rows = Path(f"historical-{side}.tsv").read_text().splitlines()
    row, = [line.split() for line in rows if line.split()[0] == "0.400000"]
    n = int(row[1])
    require(costs["side"] == side and 0 < costs["steps"] < n, "step counts")
    seconds = costs["seconds_per_step"]
    return dict(original_steps=n, original_seconds=float(row[12]), estimated_seconds=n*seconds,
                remaining_seconds=(n-costs["steps"])*seconds)


def reduction():
    info, parent = load_map("initial")
    states, labels = zip(*(load_map(f"007-{n}") for n in (32, 64)))
    epoch(states[0]["a"], states[1]["a"])
    for side, state, groups in zip((32, 64), states, labels, strict=True):
        epoch(state["a"], .4)
        opening = info["openings"][str(side)]
        require(state["index"] == 7 and state["code"] == BUILD.decode() and state["side"] == side
                and len(groups) == side**3 and opening["origin"] == ORIGINS[side]
                and state["particle_mass"] == opening["particle_mass"], "wrong input")
    cuts = compare(parent, labels, [s["particle_mass"] for s in states])
    tests = [roster for case in cuts.values()
             for roster in (case["nominal"], case["strict_if_changed"] or case["nominal"])]
    require(all(sum(map(sum, r["selection_matrix"])) == 64**3 for r in tests), "mass ledger")
    return dict(index=7, a=[s["a"] for s in states], selections=cuts,
                qualifies=all(r["pairs"] for r in tests),
                projections={n: project(n) for n in (32, 64)})


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    result = {"observe": observe, "target": reduction}[command](*map(int, args))
    print(json.dumps(result, indent=2, allow_nan=False))
