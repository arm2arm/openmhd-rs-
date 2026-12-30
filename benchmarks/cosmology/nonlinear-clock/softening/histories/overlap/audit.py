"""Audit all ID matches and compare the affected square to the REANA replay."""
import argparse
import gzip
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re

import numpy as np

from catalogs import HERE, STORE, digest, full, positions, read, records
from ledger import audit, BOX, CLOCKS, EDGES, partition, pin, require

response = full.response
ARCHIVE = HERE.parent/"full.json.gz"
EXPECTED = "9cbb92005fd5535db8d97d58398c6b966a978318d2c5a341c87edf061f385812"


def controls(extracts):
    folder = HERE/"controls"
    scripts = {f.name: digest(f) for f in (HERE/"ledger.py", HERE.parents[2]/"adaptive_overlap.py")}
    for group, cls, test in (("synth01", "Ledger", HERE/"test_ledger.py"),
                             ("bridge01", "Bridges", HERE/"test_bridges.py"),
                             ("square01", None, None)):
        if test:
            methods = re.findall(r"def test_(\w+)\(", test.read_text())
            inputs = {**scripts, test.name: digest(test)}
            if cls == "Bridges":
                inputs["bridges.py"] = digest(HERE/"bridges.py")
        else:
            methods = ["eps020"]
            inputs = {**scripts, **{k+".bin": v for k, v in extracts.items()}}
        runs = json.loads((folder/(group+".json")).read_bytes())
        require(len(runs) == len(methods) > 0, "incomplete workflow inventory")
        for method, job in zip(sorted(methods), runs):
            path = folder/(method+".txt")
            cmd = [test.name, cls+".test_"+method, "-v"] if test else ["ledger.py"]
            require(job["name"] == "c1a30-"+group+"-"+method.replace("_", "-")+".1"
                    and job["threads"] == job["cpu"] == 1
                    and job["memory"] == ("1Gi" if test else "4Gi")
                    and job["args"] == ["python3", "-B", *cmd]
                    and job["inputs"] == inputs and job["output_sha256"] == digest(path),
                    "changed REANA evidence "+method)
            if test:
                body = path.read_text()
                require("test_"+method in body and "Ran 1 test" in body and body.strip().endswith("OK"),
                        "failed synthetic control "+method)
    return json.loads((folder/"eps020.txt").read_bytes())


def comparisons(final, mesh):
    tags, adjacent = response.matrix(response.OUTER)
    for tag in tags:
        for a, b in combinations(CLOCKS, 2):
            edge = a+"_"+b
            prior = final["timing"][tag].get(edge)
            require((prior is not None) == (edge in response.EDGES), "changed time edge")
            yield tag+"_"+edge, response.key(tag, a), response.key(tag, b), prior
    for name, (small, large) in adjacent.items():
        for clock in CLOCKS:
            yield (name+"_"+clock, response.key(small, clock), response.key(large, clock),
                   final["response"][name]["clocks"][clock])
    yield "mesh_joint", "mesh", "joint", mesh["pairs"]["mesh_joint"]


def review(root):
    require(digest(ARCHIVE) == EXPECTED and EDGES == response.BINS and CLOCKS == response.CLOCKS,
            "changed original archive or binning")
    baseline = json.loads(gzip.decompress(ARCHIVE.read_bytes()))
    require(response.summarize(baseline["epochs"], response.OUTER) == baseline["summary"]
            and baseline["summary"]["passed"] is False, "changed original verdict")
    final = baseline["epochs"][-1]
    mesh = json.loads((STORE/"results.json").read_bytes())["epochs"][-1]
    ids = mass = None
    labels, parts, inputs, extracts = {}, {}, {}, {}
    for key, (folder, workflow, row) in records().items():
        state = read(root/folder, row)
        if ids is None:
            ids, mass = state["id"], state["mass"]
        require(np.array_equal(state["id"], ids) and np.all(state["mass"] == mass[0]),
                "changed IDs or masses "+key)
        xyz = np.column_stack([state[k] for k in "xyz"])
        groups = full.fof_labels(xyz, mass, ids, BOX, response.HALO["linking_length_over_spacing"])
        labels[key] = groups.tolist()
        parts[key] = partition(ids.tolist(), xyz.tolist(), labels[key])
        snap = row["files"]["particles-0003.csv"]
        if key == "mesh":
            expected = mesh["snapshots"][key]["catalogue"]
            original = mesh["snapshots"][key]["snapshot"]
        else:
            expected = final["snapshots"][key]
            original = final["snapshot_sha256"][key]
        cat = response.adaptive.catalogue(groups, ids, mass, dict(haloes=response.HALO, box_length_mpc_over_h=BOX))
        require(snap == original and all(expected[k] == v for k, v in cat.items()),
                "changed partition inventory "+key)
        inputs[key] = dict(workflow=workflow, packet=row["packet"], snapshot=snap)
        if key.startswith("eps020-"):
            extracts[key.split("-")[1]] = sha256(positions(state)).hexdigest()

    remote = controls(extracts)
    require(remote["inputs"] == extracts and remote["partitions"] == {k: parts["eps020-"+k] for k in CLOCKS},
            "independent FoF replay disagrees")
    pairs, square = {}, {}
    for name, a, b, prior in comparisons(final, mesh):
        result = audit(ids.tolist(), labels[a], labels[b], parts[a], parts[b])
        if prior is not None:
            require((prior["candidate"], prior["reference"]) == (a, b)
                    and result["membership"] == prior["membership"], "changed membership "+name)
            if prior["haloes"] is not None:
                catalogs = [mesh["snapshots"][k]["catalogue"] if name == "mesh_joint"
                            else final["snapshots"][k] for k in (a, b)]
                gates = response.compare_halo_bins(*catalogs, response.POLICY)
                require(gates == prior["haloes"] and
                        all(g["reference"]-g["candidate"] == result["bins"][lo]["change"]
                            for lo, g in gates.items()), "changed halo decision "+name)
        if name.startswith("eps020_"):
            square[name[len("eps020_"):]] = dict(bins=result["bins"], ledger_sha256=pin(result))
        pairs[name] = dict(source=a, target=b, registered_haloes=prior and prior["haloes"], **result)
    require(len(pairs) == 27 and square == remote["pairs"], "incomplete or different independent ledger")
    return dict(schema="openmhd-c1-halo-clock-overlap-v1", original_sha256=EXPECTED, inputs=inputs,
                binary=baseline["binary"], original=baseline["summary"], partitions=parts, pairs=pairs)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    opt = cli.parse_args()
    print(json.dumps(review(opt.root), sort_keys=True, separators=(",", ":"), allow_nan=False))
