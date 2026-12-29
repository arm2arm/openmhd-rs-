#!/usr/bin/env python3
"""Replay simultaneous shock constraints from the archived independent ranges."""
from collections import Counter
import gzip
from hashlib import sha256
import json
import re
import sys

from states import HERE, TOL, DEPTH, LIMIT, assess, require


SIDES = ("left", "right")
PINS = {
    "collision": ("88a44b23ca2076e8105da0f3e718284ed986ccaffe705439d59243cd48c5794d",
                  "359b4512e8065a88b7465a0a3ef7a121acd172352bf864128078dcdce51a7609"),
    "refine": ("88a127cff992b887958fe9529636dbbf778ae9a63f8716f6c8ef2330a4a770eb",
               "2ce829c0f80c22aff92dfa7417750edc7184951cd31720e3886d5be0e70bf2a2"),
    "paired": ("e2e1e1dd23db25980618eadcb79892688cd59ef6fa34bd821ae6f55e321c0302",
               "bb72bae2c78407fb34352e6af90f5671d79a642b65c762598235b0903db68db4"),
}
ISOLATED = "7961c022bad8358f74dbb07cf7d1021fdc8f98ab5315450a8a8fd7fd2f5ea589"
SOURCE = "c2344fec44c83e71f9c7f9ca126d29b49c29e2dd"
# Three workflows never started and ran again with identical inputs on 29 December.
AGAIN = {"exact_mach_two": "wit29p", "units_and_velocity_offset": "wit29p", "projection": "wit29p"}


def controls():
    folder = HERE/"controls"
    raw = (folder/"provenance.json").read_bytes()
    meta = json.loads(raw)
    test = HERE/"test_states.py"
    files = [test, HERE/"states.py", HERE.parents[1]/"jump/entropy_jump.py",
             HERE.parents[2]/"collision/front.py"]
    hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in files}
    names = set(re.findall(r"def test_(\w+)\(", test.read_text()))
    require(len(names) == 8 and meta["revision"] == SOURCE and meta["runs"].keys() == names,
            "common-state controls")
    for key, job in meta["runs"].items():
        blob = (folder/(key+".txt")).read_bytes()
        args = ["python3", "-B", test.name, "States.test_"+key, "-v"]
        require(job["inputs"] == hashes and job["args"] == args and job["group"] == AGAIN.get(key, "wit27p")
                and job["name"] == f"om26-{job['group']}-{key.replace('_', '-')}.1"
                and job["return_code"] == 0 and job["threads"] == job["cpu"] == 1
                and job["memory"] == "1Gi" and job["resources"][-1] == "1073741824"
                and job["trailing_lfs_removed"] in (0, 1)
                and sha256(blob).hexdigest() == job["archived_sha256"]
                and sha256(blob+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"]
                and ("test_"+key).encode() in blob and b"Ran 1 test" in blob
                and blob.strip().endswith(b"OK"), "failed control "+key)
    return sha256(raw).hexdigest()


def read(path, tag):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == tag, "changed input "+str(path))
    return json.loads(raw)


def inputs(family):
    isolated = family == "collision"
    base = HERE.parents[2]/"collision" if isolated else HERE.parents[1]/family
    ref, meta = PINS[family]
    saved = read(base/("results.json" if isolated else "through-192.json"), ref)
    rows = base/"rows"
    manifest = read(rows/"provenance.json", meta)
    require(saved["passed"] and saved["binary"] == manifest["binaries"]["sheet-force"]
            and saved["revision"] == manifest["revision"] and len(saved["cases"]) == (6 if isolated else 2),
            "unreleased control "+family)
    for name, case in saved["cases"].items():
        job = manifest["runs"][name]
        require(job["return_code"] == 0 and job["inputs"] == {"solver": saved["binary"]}
                and job["trailing_lfs_removed"] in (0, 1) and job["compression"] == "gzip",
                "invalid job "+name)
        blob = (rows/(name+".txt.gz")).read_bytes()
        require(sha256(blob).hexdigest() == job["archived_sha256"] == case["archived_sha256"],
                "changed stored history "+name)
        native = gzip.decompress(blob)+b"\n"*job["trailing_lfs_removed"]
        require(sha256(native).hexdigest() == job["output_sha256"] == case["output_sha256"],
                "changed native history "+name)
        if not isolated:
            require(case["passed"] and case["end"] == 192 and case["clock"] in (384, 768)
                    and case["n"] == 128 and saved["through"] == 192, "sheet inventory")
        yield name, case


def summary(track, original, reversal):
    counts, later, prior = [{k: Counter() for k in SIDES} for _ in range(3)]
    frames, overlaps, both = [], [], []
    require(len(track) == original["frames"] and all(a["step"] < b["step"] for a, b in zip(track, track[1:])),
            "track coverage")
    for row in track:
        record = {k: row[k] for k in ("step", "a", "t") if k in row}
        for side in SIDES:
            site = row[side]
            item = assess(site)
            record[side] = dict(item, face=site["face"])
            prior[side][item["prior"]] += 1
            counts[side][item["status"]] += 1
            if reversal is not None and row["a"] >= reversal:
                later[side][item["status"]] += 1
        if all(record[s]["prior"] == "overlap" for s in SIDES):
            overlaps.append(row["step"])
        if all(record[s]["status"] == "witness" for s in SIDES):
            both.append(row["step"])
        frames.append(record)
    require(prior == original["counts"] and overlaps == original["simultaneous_steps"],
            "changed original decisions")
    if reversal is not None:
        for side in SIDES:
            require(sum(later[side].values()) == sum(original["after_reversal"][side].values()),
                    "changed reversal coverage")
    return dict(counts=counts, prior=prior, after_reversal=later if reversal is not None else None,
                simultaneous_witnesses=both, observations=frames)


def review():
    checked = controls()
    historical = read(HERE.parents[1]/"jump/jump-128.json", ISOLATED)["isolated"]
    require(historical["decision_sha256"] == PINS["collision"][0], "collision decision")
    cases = {}
    for family in PINS:
        for name, case in inputs(family):
            if family == "collision":
                source, series, reversal = historical["cases"][name], case["front"]["track"], None
            else:
                profiles = case["profiles"]
                source, reversal = profiles["screen"], profiles["reversal_a"]
                series = source["track"]
            cases[name] = summary(series, source, reversal)
    require(len(cases) == 10, "comparison inventory")
    return dict(sources=PINS, original_jump=ISOLATED, tolerance=TOL, controls_sha256=checked,
                depth=DEPTH, nodes_per_search=LIMIT, cases=cases)


def compact(result):
    """Counts, epochs and extremes without the state pair of every epoch."""
    for case in result["cases"].values():
        rows = case.pop("observations")
        items = [r[s] for r in rows for s in SIDES]
        case["max_nodes"] = max(i["nodes"] for i in items)
        case["max_residual"] = max((i["witness"]["max_residual"] for i in items if i["witness"]), default=None)
        case["excluded_steps"] = {s: [r["step"] for r in rows if r[s]["status"] == "excluded"] for s in SIDES}
    return result


if __name__ == "__main__":
    out = review()
    if sys.argv[1:] != ["--full"]:
        out = compact(out)
    print(json.dumps(out, sort_keys=True, allow_nan=False, separators=(",", ":")))
