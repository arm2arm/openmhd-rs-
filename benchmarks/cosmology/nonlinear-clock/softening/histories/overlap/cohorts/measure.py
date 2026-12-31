"""Replay the registered #66 cohort study on the native REANA outputs."""
import argparse
from collections import defaultdict
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

import numpy as np

from cohort import centre, contrasts, describe, moment, nearest, relative, require

HERE = Path(__file__).resolve().parent
HISTORY = HERE.parents[1]
sys.path.insert(0, str(HERE.parent))
from catalogs import CLOCKS, digest, full, records, unpack
from ledger import BOX, N, partition

short = full.short
reference = short.reference
WINDOW = dict(particles=N, length_mpc_over_h=BOX)
PRIMARY = [742, 5580, 14165, 54604, 72249, 194481, 195230]
PAIRS = [(742, 234278, 741), (5580, 1549, 1550)]
LEDGER = "7e0581417219f5c67fe5738b8a1620e0b38f1804ddcfd3ac3ae84e563eac9974"
EDGES = dict(pm="coarse_fine", pm_tight="local_joint", local="coarse_local", local_fine="fine_joint")
TAG = "eps020-"


def controls():
    folder = HERE/"controls"
    test = HERE/"test_cohort.py"
    inputs = {p.name: digest(p) for p in (test, HERE/"cohort.py")}
    names = sorted(re.findall(r"def test_(\w+)\(", test.read_text()))
    meta = folder/"cohort01.json"
    runs = json.loads(meta.read_bytes())
    require(len(names) == len(runs) == 7, "test inventory")
    for key, job in zip(names, runs):
        output = folder/(key+".txt")
        method = "Cohort.test_"+key
        require(job["name"] == "c1a30-cohort01-"+key.replace("_", "-")+".1"
                and job["inputs"] == inputs and job["output_sha256"] == digest(output)
                and job["args"] == ["python3", "-B", test.name, method, "-v"]
                and job["threads"] == job["cpu"] == 1 and job["memory"] == "1Gi"
                and method in output.read_text() and "Ran 1 test" in output.read_text()
                and output.read_text().strip().endswith("OK"), "failed preflight "+key)
    return digest(meta)


def groups(ids, data, name, prior):
    positions = reference.vectors(data, "")
    labels = full.fof_labels(positions, data["mass"], ids, BOX, .2).tolist()
    require(partition(ids.tolist(), positions.tolist(), labels) == prior["partitions"][TAG+name],
            "changed partition")
    members = defaultdict(list)
    for i, g in enumerate(labels):
        members[g].append(i)
    return {int(ids[v[0]]): v for v in members.values() if len(v) >= 64}


def select(states, prior):
    ids = states["coarse"]["id"]
    coarse, local = (groups(ids, states[k], k, prior) for k in ("coarse", "local"))
    row = prior["pairs"]["eps020_coarse_local"]
    require(row["bins"]["256"]["crossings"]["256"]["up"] == PRIMARY, "changed crossings")
    target = {g["leader"]: g["best_leader"] for g in row["left"]
              if g["leader"] in PRIMARY and g["reciprocal"]}
    require(len(set(target.values())) == 7 and all(256 <= len(local[g]) < 512 for g in target.values()),
            "changed target inventory")
    selected = {"c"+str(i): members for i, members in coarse.items()}
    selected.update({"l"+str(i): members for i, members in local.items() if 256 <= len(members) < 512})
    retained = sorted(i for members in coarse.values() for i in members)
    selected.update(all=list(range(N)), retained=retained, field=sorted(set(range(N))-set(retained)))
    for a, b, t in PAIRS:
        require(t == target[a], "unexpected merger")
        selected["union"+str(t)] = sorted(coarse[a]+coarse[b])
        for k in (a, b):
            sample = sorted(set(coarse[k]) & set(local[t]))
            links = next(g["dominated"] for g in row["right"] if g["leader"] == t)
            require(len(sample) == next(g["shared"] for g in links if g["leader"] == k),
                    "wrong intersection")
            selected["i"+str(k)] = sample

    excluded = set(PRIMARY) | {b for _, b, _ in PAIRS}

    def peers(lo, hi):
        return sorted(i for i, v in coarse.items() if lo <= len(v) < hi
                      and i not in excluded)

    def sample(left, right, prefix="c"):
        return [[prefix+str(k) for k in keys] for keys in (left, right)]

    tests = dict(primary=sample(PRIMARY, peers(128, 256)), broad=sample(PRIMARY, peers(128, 512)),
                 singles=sample(PRIMARY[2:], peers(224, 256)),
                 secondaries=sample([b for _, b, _ in PAIRS], peers(64, 128)),
                 targets=sample(target.values(), sorted(i for i, v in local.items()
                                if 256 <= len(v) < 512 and i not in target.values()), "l"))
    positions = reference.vectors(states["coarse"], "")
    centres = {i: centre(positions[members].tolist()) for i, members in coarse.items()}
    for k in PRIMARY:
        tests["near"+str(k)] = sample([k], nearest(centres, k, peers(128, 256)))
    inventory = {name: dict(n=len(indices), sha256=sha256(ids[indices].astype("<u8").tobytes()).hexdigest())
                 for name, indices in selected.items()}
    return selected, tests, inventory


def measure(values, selected, tests, periodic):
    rows = {k: moment(values[v].tolist()) for k, v in selected.items()}
    comparisons = {k: describe(rows, *sets) for k, sets in tests.items()}
    pairs = {prefix+str(t): relative(rows[prefix+str(a)], rows[prefix+str(b)], periodic)
             for a, b, t in PAIRS for prefix in ("c", "i")}
    sample = comparisons["primary"]["total"]["selected"]
    total = rows["all"]["total"]
    share = (sample["rms"]/total)**2*sample["n"]/N if total else None
    return dict(groups=rows, comparisons=comparisons, relative=pairs, seven_squared_share=share)


def aligned(states, template):
    for k, s in states.items():
        require(np.array_equal(s["id"], template["id"]) and np.all(s["mass"] == template["mass"][0]),
                "changed common inventory "+k)


def history(root, runs, index, epoch):
    states = {}
    for key in CLOCKS:
        folder, _, row = runs[TAG+key]
        path = root/folder/f"particles-{index:04}.csv"
        require(json.loads((path.parent/"receipt.json").read_bytes()) == row
                and digest(path) == row["files"][path.name] == epoch["snapshot_sha256"][TAG+key]
                and row["epochs"][index] == epoch["scale_factor"], "wrong epoch "+key)
        states[key] = short.old.read_particles(path, WINDOW, epoch["scale_factor"])
    return states


def load():
    controls()
    path = HERE.parent/"ledger.json.gz"
    require(digest(path) == LEDGER, "changed overlap audit")
    prior = json.loads(gzip.decompress(path.read_bytes()))
    source = HISTORY/"full.json.gz"
    require(digest(source) == prior["original_sha256"], "changed comparison")
    return prior, json.loads(gzip.decompress(source.read_bytes()))["epochs"]


def check(total, expected):
    require(math.isclose(total, expected, rel_tol=5e-13), "changed registered RMS")


def fields(states, label):
    periodic = label == "position"
    raw = {k: reference.vectors(v, "" if periodic else "v") for k, v in states.items()}
    vectors, residual = contrasts(raw, periodic)
    scale = max(100., *(float(np.max(np.abs(x))) for x in raw.values()))
    require(np.max(np.abs(residual)) <= 32*math.ulp(scale), "interaction inconsistency")
    pairs = dict(pm=("fine", "coarse"), local=("local", "coarse"), pm_tight=("joint", "local"),
                 local_fine=("joint", "fine"), joint=("joint", "coarse"))
    if "s123" in states:
        pairs.update({k+"_error": (k, "s123") for k in (*CLOCKS, "s62")})
    wraps = {}
    if periodic:
        for key, (a, b) in pairs.items():
            wraps[key] = int(np.any(vectors[key] != raw[a]-raw[b], axis=1).sum())
        wraps["interaction"] = int(np.any(vectors["interaction"] != vectors["local_fine"]-vectors["local"],
                                          axis=1).sum())
    return vectors, wraps


def short_records():
    late = short.inventory("late", full.h.CASES)
    shared = reference.inventory(reference.HERE/"rows")
    for folder, source, filename in ((HISTORY/"late", late, "trajectory.tar.gz"),
                                    (reference.HERE/"rows", shared, "endpoint.tar.gz")):
        runs = json.loads((folder/"provenance.json").read_bytes())["runs"]
        for key, row in source.items():
            if key.startswith(TAG):
                require(row["initial"] == full.h.LATE and row["binary"] == full.h.base.SOLVER,
                        "wrong source "+key)
                yield key, row, runs[key]["name"], filename


def restart(folder, template):
    fixed = folder/(TAG+"coarse")/"particles-0000.csv"
    require(digest(fixed) == full.h.LATE, "changed late start")
    initial = short.old.read_particles(fixed, WINDOW, 1.)
    states, inputs = {}, {}
    for key, row, name, filename in short_records():
        path = folder/key
        require(json.loads((path/"receipt.json").read_bytes()) == row
                and all(digest(path/f) == h for f, h in row["files"].items()), "changed packet "+key)
        if filename == "endpoint.tar.gz":
            state = reference.particles(folder, key, row, initial)
        else:
            audit = json.loads(json.dumps(full.h.audit(path, "late", key)))
            require(all(row[k] == v for k, v in audit.items()), "changed clock "+key)
            state = short.old.read_particles(path/"particles-0001.csv", WINDOW, reference.END)
        drift = reference.momentum_error(state, initial)
        require(drift < 1e-10, "momentum "+key)
        states[key[len(TAG):]] = state
        inputs[key] = dict(workflow=name, packet=row["packet"], snapshot=row["files"]["particles-0001.csv"],
                           momentum=drift, initial=row["initial"])
    aligned(dict(states, initial=initial), template)
    require(set(states) == {*CLOCKS, "s62", "s123"}, "incomplete common restart")
    return states, inputs


def epoch(states, selected, tests, original=None):
    results = {}
    if original is None:
        short_data = json.loads((HISTORY/"short.json").read_bytes())["late"]
        shared = json.loads((reference.HERE/"results.json").read_bytes())["clock"]["eps020"]
    for field in ("position", "velocity"):
        vectors, wraps = fields(states, field)
        rows = {k: measure(v, selected, tests, field == "position") for k, v in vectors.items()}
        if original is None:
            for k in CLOCKS:
                check(rows[k+"_error"]["groups"]["all"]["total"], short_data[TAG+k][field+"_rms"])
            diff = rows["s62_error"]["groups"]["all"]["total"]
            if field == "position":
                check(diff/.02, shared["position_rms_over_softening"])
            else:
                scale = reference.rms(reference.vectors(states["s123"], "v"))
                check(diff/scale, shared["relative_velocity_rms"])
        else:
            for k, edge in EDGES.items():
                check(rows[k]["groups"]["all"]["total"], original["timing"]["eps020"][edge][field+"_rms"])
        results[field] = dict(wraps=wraps, responses=rows)
    return dict(a=original["scale_factor"] if original else reference.END, **results)


def review(root, late):
    prior, epochs = load()
    runs = records()
    final = history(root, runs, 3, epochs[-1])
    template = final["coarse"]
    aligned(final, template)
    selected, tests, inventory = select(final, prior)
    series = []
    for i, original in enumerate(epochs, 1):
        states = final if i == 3 else history(root, runs, i, original)
        aligned(states, template)
        series.append(epoch(states, selected, tests, original))
    states, inputs = restart(late, template)
    for k in CLOCKS:
        _, name, row = runs[TAG+k]
        inputs["full-"+TAG+k] = dict(workflow=name, packet=row["packet"], files=row["files"])
    return dict(schema="openmhd-c1-fixed-cohorts-v1", ledger=LEDGER, solver=full.h.base.SOLVER,
                tests=controls(), inputs=inputs, cohorts=inventory, comparisons=tests, histories=series,
                restart=epoch(states, selected, tests))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("late", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--unpack", type=Path)
    args = cli.parse_args()
    if args.list or args.unpack:
        for key, row, name, filename in short_records():
            if args.list:
                print(key, name, filename)
            else:
                unpack(args.unpack/key/filename, args.late/key, row)
    else:
        print(json.dumps(review(args.root, args.late), sort_keys=True, separators=(",", ":"), allow_nan=False))
