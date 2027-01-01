"""Close the four membership comparisons at a=0.4 in original dark ID order."""
from collections import Counter
import json
from math import log
from pathlib import Path
import sys

import numpy as np

from cosmic_groups import require
from lineage import epoch, unpack
from measure import ORIGINS, compare, load_map
from pair import coincident, digest, displacement, phase, read

SIDES = (32, 64)
PARENT = "405522b37014ad989490de338c148a24b6a9b48b9c02c7cdde0e01d222b826b4"


def load(code, side):
    name = f"{code}-{side}"
    data = read(name+".json")
    plan = data["plan"]
    row = data["end"]
    require(plan["kind"] == code and plan["side"] == row["side"] == side and
            row["index"] == 7 and row["mapping"]["stride"] == 1, "wrong sample")
    if code == "native":
        require(data["restart_equal"] and row["a"] == data["frames"][-1]["a"] == .4 and
                plan["inputs"]["opening.bin"] == ORIGINS[side], "native binding")
    epoch(.4, row["a"])
    labels = unpack(row["mapping"], name+".gz")
    require(len(labels) == side**3 and np.all(labels <= np.arange(len(labels))) and
            np.array_equal(labels[labels], labels), "component IDs")
    counts = Counter(labels.tolist())
    require(len(counts) == row["groups"] and sorted(counts.values(), reverse=True)[:10]
            == row["largest"] and counts.total() == side**3, "component inventory")
    return row, labels


def same(side):
    n, left = load("native", side)
    r, right = load("ref", side)
    require(n["particle_mass"] == r["particle_mass"], "dark mass")
    delta = displacement(phase("native", 7, side, n), phase("ref", 7, side, r))
    return dict(side=side, native=n, reference=r, phase=delta,
                log_time_gap=abs(log(n["a"]/r["a"])), connected_pairs=coincident(left, right))


def edges(ref, native, cut):
    """Report each eligible group's strongest overlap even when its partner fails."""
    require(len(ref) == len(native) > 0 and cut > 0, "inventory")
    rc, nc = Counter(ref), Counter(native)
    offset = len(ref)+1
    best, reverse = {}, {}
    for (r, n), count in Counter(zip(ref, native, strict=True)).items():
        # Pick the lowest ID for tied diagnostics. Ties cannot pass a strict majority.
        if rc[r] >= cut:
            best[r] = max(best.get(r, (0, 0)), (count, -n))
        if nc[n] >= cut:
            reverse[n] = max(reverse.get(n, (0, 0)), (count, -r))

    def entry(r, n, shared):
        return dict(ref=r+offset, native=n+offset, shared=shared, ref_count=rc[r],
                    native_count=nc[n], above_cut=min(rc[r], nc[n]) >= cut,
                    majority=2*shared > max(rc[r], nc[n]))

    forward = [entry(r, -neg, k) for r, (k, neg) in sorted(best.items())]
    back = [entry(-neg, n, k) for n, (k, neg) in sorted(reverse.items())]

    def accepted(rows):
        return {v["ref"]: v["native"] for v in rows if v["above_cut"] and v["majority"]}

    links = accepted(forward)
    require(links == accepted(back) and len(links) == len(set(links.values())), "unique match")
    return links, dict(cut=cut, matches=len(links), from_reference=forward, from_native=back)


def close(reference, native, links):
    def ids(row):
        return row["coarse_id"], row["fine_id"]
    paired = {ids(row) for row in native}
    rows = []
    for row in reference:
        c, f = ids(row)
        counterpart = links[0].get(c), links[1].get(f)
        rows.append(dict(reference=[c, f], native=list(counterpart), closed=counterpart in paired))
    return dict(reference_pairs=len(rows), native_pairs=len(paired),
                recovered=sum(r["closed"] for r in rows), paths=rows)


def joint():
    info, parent = load_map("initial")
    require(info["mapping"]["sha256"] == PARENT and info["shifted_rejected"], "parent map")
    target = read("target-7.json")
    labels, selection = {}, {}
    for code in ("ref", "native"):
        states, maps = zip(*(load(code, s) for s in SIDES))
        epoch(states[0]["a"], states[1]["a"])
        masses = [r["particle_mass"] for r in states]
        for s, m in zip(SIDES, masses, strict=True):
            opening = info["openings"][str(s)]
            require(opening["origin"] == ORIGINS[s] and opening["particle_mass"] == m, "origin")
        selection[code] = compare(parent, maps, masses)
        labels[code] = [v.tolist() for v in maps]
        if code == "ref":
            require(target["index"] == 7 and target["a"] == [r["a"] for r in states] and
                    json.loads(json.dumps(selection[code])) == target["selections"], "target drift")
    result = {}
    for cut in (64, 100):
        r, n = [selection[code][cut] for code in ("ref", "native")]
        require(r["strict_cuts"] == n["strict_cuts"], "different physical mass cuts")
        result[cut] = {}
        for rule in ("nominal", "strict"):
            floors = r["nominal"]["cuts"] if rule == "nominal" else r["strict_cuts"]
            matches, diagnostic = zip(*(edges(a, b, floor) for a, b, floor in
                                       zip(labels["ref"], labels["native"], floors, strict=True)))
            def selected(row):
                return (rule == "strict" and row["strict_if_changed"] or row["nominal"])["pairs"]
            result[cut][rule] = dict(sides=diagnostic, **close(selected(r), selected(n), matches))
    return dict(parent_sha256=PARENT, cross_resolution=selection, cross_code=result)


def controls():
    a = [0]*4+[4]*4
    require(edges(a, a, 4)[0] == {9: 9, 13: 13}, "identity")
    require(not edges(a, [0, 0, 2, 2]*2, 2)[0], "half")
    require(not edges(a, [0]*8, 4)[0], "one sided")
    require(not edges(a, a, 5)[0], "empty")
    b = [0]*3+[3]*5
    require(edges(a, b, 4)[0] == {13: 12}, "below floor")
    require(edges(a, b, 3)[0] == {9: 9, 13: 12}, "partial")
    try:
        edges(a, a[:-1], 1)
    except ValueError as exc:
        require(str(exc) == "inventory", "unexpected rejection")
    else:
        raise ValueError("truncation")
    row = [dict(coarse_id=9, fine_id=13)]
    links = [{9: 9}, {13: 13}]
    require(close(row, row, links)["recovered"] == 1 and
            close(row, [], links)["recovered"] == 0 and
            close(row, row, [{9: 9}, {}])["recovered"] == 0, "four edges")
    return dict(passed=["identity", "half", "one sided", "empty", "below floor", "partial",
                        "truncation", "four edges"])


if __name__ == "__main__":
    command, *args = sys.argv[1:]
    result = {"test": controls, "same": same, "joint": joint}[command](*map(int, args))
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
