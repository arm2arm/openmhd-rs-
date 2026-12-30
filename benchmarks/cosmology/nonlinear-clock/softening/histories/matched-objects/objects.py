"""Measure the final counterpart ledger and prepare or verify the independent cell checks."""
import argparse
from hashlib import sha256
import json
from math import pi
from pathlib import Path
from statistics import median

import numpy as np
from scipy.spatial import cKDTree

from archive import CASES, GADGET, HERE, archive, common, control_receipts, digest
from haloes import Partition, balance, centre, require

COARSE, LOCAL = "eps020-coarse", "eps020-local"
SEVEN = (742, 5580, 14165, 54604, 72249, 194481, 195230)
JOINS = {742: 234278, 5580: 1549}
RADIUS = 100.*(3*256/(800*pi*64**3))**(1/3)


def packet(ids, x):
    """Provide exact sorted records to the independent Python reader."""
    data = np.empty(len(ids), dtype=[("id", "<u8"), ("xyz", "<f8", 3)])
    data["id"], data["xyz"] = ids, x
    return data.tobytes()


def positions(cache, key, checks, expected):
    path = cache/f"3-{key}.npz"
    require(digest(path) == checks[key], key+" corrupt reduction")
    with np.load(path, allow_pickle=False) as data:
        raw, x, labels = str(data["raw"]), data["positions"], data["labels"]
    require(raw == expected[key] and x.shape == (64**3, 3) and np.all((0 <= x) & (x < 100))
            and labels.shape == (64**3,), key+" snapshot")
    return x, labels


def fingerprint(group, ids):
    members = np.sort(ids[group]).astype("<u8")
    return [len(group), sha256(members.tobytes()).hexdigest()]


def read_inputs(cache, matched):
    import gzip
    control_receipts()
    plan, reports, _ = archive()
    ids, mass = common(matched/"3", 3, plan, reports[-1])
    history = json.loads(gzip.decompress((HERE.parent/"full.json.gz").read_bytes()))
    expected = history["epochs"][-1]["snapshot_sha256"]
    expected.update({k: reports[-1]["receipts"][k]["raw"]["sha256"] for k in GADGET})
    checks = json.loads((cache/"3.json").read_bytes())
    require(set(checks) == set(expected) == set(CASES), "final inventory")
    return ids, float(mass[0]), checks, expected


def anchors_for(coarse, x):
    result = {}
    for leader, rows in coarse.members.items():
        if 128 <= len(rows) < 512:
            result[str(leader)] = dict(ids=[coarse.ids[i] for i in rows],
                                       coarse_centre=centre(x[rows].tolist(), 100.)[0])
    require(len(result) == 110 and sum(len(r["ids"]) < 256 for r in result.values()) == 75,
            "anchor inventory")
    return result


def anchor_bytes(anchors):
    return (json.dumps(anchors, sort_keys=True, allow_nan=False)+"\n").encode()


def stage(cache, matched, target):
    ids, _, checks, expected = read_inputs(cache, matched)
    x, labels = positions(cache, COARSE, checks, expected)
    coarse = Partition(ids.tolist(), labels.tolist())
    anchors = anchors_for(coarse, x)
    target.mkdir(parents=True, exist_ok=False)
    (target/"anchors.json").write_bytes(anchor_bytes(anchors))
    for k in CASES:
        x, _ = positions(cache, k, checks, expected)
        (target/(k+".bin")).write_bytes(packet(ids, x))


def verify(key, rows, ids, x, anchors, receipt):
    inputs = {"anchors.json": sha256(anchor_bytes(anchors)).hexdigest(),
              "ordered.bin": sha256(packet(ids, x)).hexdigest(),
              "spatial.py": digest(HERE/"spatial.py")}
    out = sha256((json.dumps(rows, sort_keys=True)+"\n").encode()).hexdigest()
    lines = receipt["receipt"].splitlines()
    require(receipt["inputs"] == inputs and all(h+"  "+k in lines for k, h in inputs.items())
            and receipt["args"] == ["python3", "-B", "spatial.py"]
            and receipt["cpu"] == receipt["threads"] == 1 and receipt["memory"] == "2Gi"
            and lines[-2:] == ["status 0", out+"  progress"] and receipt["output_sha256"] == out,
            key+" REANA aperture mismatch")


def summarize(objects, sample):
    changes = {field: [] for field in ("size", "inner", "radius", "fixed")}
    total = {field: 0 for field in ("gained", "gained_inside", "lost", "lost_inside")}
    for leader in sample:
        obj = objects[leader]
        for field in changes:
            changes[field].append(obj["measurements"][LOCAL][field]-obj["measurements"][COARSE][field])
        for field in total:
            total[field] += obj["changes"][field]
    require(sum(changes["size"]) == total["gained"]-total["lost"], "unbalanced cohort")
    return dict(n=len(sample), members=total, changes={
        k: dict(net=sum(v), median_absolute=median(list(map(abs, v)))) for k, v in changes.items()})


def crosscheck(objects):
    entrants = [k for k, obj in objects.items() if obj["size"] < 256
                and 256 <= obj["measurements"][LOCAL]["size"] < 512]
    stable = [k for k, obj in objects.items() if obj["size"] >= 256]
    local = [objects[k]["measurements"][LOCAL] for k in entrants+stable]
    require(sorted(entrants) == list(SEVEN) and len(stable) == 35
            and all(row["reciprocal"] and 256 <= row["size"] < 512 for row in local)
            and len({row["leader"] for row in local}) == 42, "failed edge reconciliation")
    samples = dict(seven=entrants, joins=list(JOINS), singles=[k for k in entrants if k not in JOINS],
                   remaining=[k for k, obj in objects.items() if obj["size"] < 256 and k not in SEVEN],
                   stable=stable)
    return {k: summarize(objects, v) for k, v in samples.items()}


def measure(cache, matched):
    ids, mass, checks, expected = read_inputs(cache, matched)
    keys = ids.tolist()
    x, labels = positions(cache, COARSE, checks, expected)
    coarse = Partition(keys, labels.tolist())
    anchors = anchors_for(coarse, x)
    objects = {int(k): dict(size=len(v["ids"]), measurements={}) for k, v in anchors.items()}
    local = Partition(keys, positions(cache, LOCAL, checks, expected)[1].tolist())
    reference = Partition(keys, positions(cache, GADGET[0], checks, expected)[1].tolist())
    refbin = [k for k, rows in reference.members.items() if 256 <= len(rows) < 512]
    require(len(refbin) == 43, "reference bin")
    other, spheres, external = {}, {}, {}
    receipt_file = HERE/"spatial.json"
    runs = json.loads(receipt_file.read_bytes())
    require(set(runs) == set(CASES) and len({r["name"] for r in runs.values()}) == len(runs),
            "missing or repeated aperture jobs")
    for k in CASES:
        x, labels = positions(cache, k, checks, expected)
        target = Partition(keys, labels.tolist())
        tree = cKDTree(x, boxsize=100.)
        selected = {}
        for leader, obj in objects.items():
            rows = coarse.members[leader]
            row = coarse.match(leader, target)
            c, span = centre(x[rows].tolist(), 100.)
            fixed = anchors[str(leader)]["coarse_centre"]
            inner = tree.query_ball_point(c, RADIUS/2)
            here = tree.query_ball_point(c, RADIUS)
            there = tree.query_ball_point(fixed, RADIUS)
            selected[str(leader)] = [fingerprint(indices, ids) for indices in (inner, here, there)]
            if k in (COARSE, LOCAL):
                spheres[leader, k] = set(here)
            row.update(centre=c, max_axis_span=span, inner=len(inner), radius=len(here),
                       fixed=len(there), mass=len(here)*mass)
            obj["measurements"][k] = row
        verify(k, selected, ids, x, anchors, runs[k])
        other[k] = {leader: local.match(coarse.match(leader, local)["leader"], target)
                    for leader in SEVEN}
        for leader, secondary in JOINS.items():
            extra = other[k][leader]["secondary"] = coarse.match(secondary, target)
            if k == LOCAL:
                require(extra["leader"] == other[k][leader]["leader"]
                        and 2*extra["shared"] > len(coarse.members[secondary]), "contributor")
        external[k] = {leader: reference.match(leader, target) for leader in refbin}
    for leader, obj in objects.items():
        original, revised = coarse.members[leader], local.members[obj["measurements"][LOCAL]["leader"]]
        obj["changes"] = balance(original, revised, spheres[leader, COARSE], spheres[leader, LOCAL])
    return dict(anchors_sha256=sha256(anchor_bytes(anchors)).hexdigest(), inputs=expected,
                particle_mass=mass, radius=RADIUS, groups=objects, samples=crosscheck(objects),
                local_anchors=other, reference_anchors=external, independent=digest(receipt_file))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache", type=Path)
    cli.add_argument("matched", type=Path)
    cli.add_argument("--stage", type=Path)
    opts = cli.parse_args()
    if opts.stage:
        stage(opts.cache, opts.matched, opts.stage)
    else:
        print(json.dumps(measure(opts.cache, opts.matched), sort_keys=True, indent=2, allow_nan=False))
