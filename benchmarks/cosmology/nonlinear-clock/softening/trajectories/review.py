#!/usr/bin/env python3
"""Replay six short gravity trajectories and the earlier 31-interval control."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

import run_case as runner
from run_case import BINARY, CASES, END, FILES, HERE, REVISION, SOURCE, require
from check import neighbours, snapshot
sys.path.insert(0, str(HERE.parents[1]))
import late_packets
import late_review as old

LENGTH, BASE = 100., "eps010-s123"
COHORTS = [("eps005", "eps010", 1197, 2339), ("eps010", "eps020", 7271, 12537)]


def inventory(folder):
    meta = json.loads((folder/"provenance.json").read_bytes())
    require(meta["revision"] == REVISION and meta["binaries"]["cosmology-box"] == BINARY
            and set(meta["runs"]) == set(CASES), "build or run inventory")
    inputs = {"initial.csv": SOURCE, "solver": BINARY, "run_case.py": old.digest(HERE/"run_case.py"),
              "softening_case.py": old.digest(HERE.parent/"softening_case.py")}
    records = {}
    for key, job in meta["runs"].items():
        body = (folder/(key+".txt")).read_bytes()
        record = json.loads(body)
        require(job["return_code"] == 0 and job["inputs"] == inputs
                and job["args"] == ["python3", "-B", "run_case.py", key]
                and job["threads"] == job["cpu"] == 8 and job["memory"] == "20Gi"
                and job["trailing_lfs_removed"] in (0, 1)
                and sha256(body).hexdigest() == job["archived_sha256"]
                and sha256(body + b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"]
                and record["case"] == key and record["command"] == runner.arguments(key)
                and record["revision"] == REVISION and record["binary"] == BINARY
                and record["initial"] == SOURCE and set(record["files"]) == set(FILES), key)
        records[key] = record
    return records


def particles(folder, key, record, initial):
    native = folder/key
    require(json.loads((native/"receipt.json").read_bytes()) == record
            and all(old.digest(native/k) == record["files"][k] for k in FILES), "wrong native files")
    runner.verify(key, (native/FILES[0]).read_text(), (native/FILES[1]).read_text())
    points = old.read_particles(native/FILES[2], old.WINDOW, END)
    require(all(np.array_equal(initial[k], points[k]) for k in ("id", "mass")), "ID or mass")
    return points


def vectors(points, prefix):
    return np.column_stack([points[prefix+k] for k in "xyz"])


def momentum_error(points, initial):
    scale = np.sum(initial["mass"]*np.linalg.norm(vectors(initial, "q"), axis=1))
    net = initial["mass"] @ (vectors(points, "q")-vectors(initial, "q"))
    return float(np.linalg.norm(net)/scale)


def delta(candidate, reference):
    x = vectors(candidate, "") - vectors(reference, "")
    x -= LENGTH*np.rint(x/LENGTH)
    return x, vectors(candidate, "v") - vectors(reference, "v")


def rms(vector):
    return float(np.sqrt(np.sum(vector**2)/len(vector)))


def summarize(vector, selected, norm):
    total = rms(vector)
    squares = np.sum(vector**2, axis=1)
    return dict(rms=total, scaled=total/norm, inside=rms(vector[selected]),
                outside=rms(vector[~selected]), max=float(np.sqrt(squares.max())),
                inside_share=float(squares[selected].sum()/squares.sum()) if total else None)


def cross_clock(coarser, finer):
    # Compare vectors before taking norms. Each displacement is already unwrapped.
    require(np.max(np.abs(coarser[0]-finer[0])) < LENGTH/2, "ambiguous position difference")
    report = {}
    for label, small, large in zip(("position", "velocity"), finer, coarser):
        difference, response = rms(large-small), rms(small)
        report[label] = dict(rms=difference, relative=difference/response if response else None)
    return report


def review(start, folder, previous):
    initial = old.read_particles(start, old.WINDOW, 1.)
    catalogue = snapshot(start.read_bytes())
    records = inventory(HERE/"rows")
    points = {k: particles(folder, k, row, initial) for k, row in records.items()}
    points["refined"], records["refined"] = old.read_case(previous, "refined", initial)
    require(records["refined"]["binary"] == BINARY, "previous build")
    drift = {k: momentum_error(p, initial) for k, p in points.items()}
    checks = {k+"_momentum": v < 1e-10 for k, v in drift.items()}
    plan = old.protocol()
    limits = json.loads(old.PLAN.read_bytes())["limits"]
    require(limits == dict(position_rms_over_softening=0.00207873, relative_velocity_rms=0.0005504),
            "clock limits changed")
    timing, extra, response = {}, {}, {}
    with tempfile.TemporaryDirectory() as work:
        cache = Path(work)

        def extract(key):
            old.extract(points[key], cache/(key+".npz"), records[key])

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(extract, points))
        reference = {k: old.structure(cache, k, dict(records[k]), None, plan) for k in points}

        def compare(a, b):
            result = dict(files=records[a]["files"], candidate=a, reference=b)
            old.structure(cache, a, result, reference[b], plan)
            edges = plan["haloes"]["count_edges"]
            required = plan["haloes"]["required_bin_lower_edges"]
            counts = result["groups"]["counts"]
            baseline = np.bincount(reference[b][1])
            ref_counts = np.histogram(baseline, bins=edges)[0].tolist()
            require(len(result["bands"]) == 4 and len(counts) == len(edges)-1 and len(required) == 2,
                    "bands or bins")
            result["required_bins"] = {str(lo): dict(candidate=counts[edges.index(lo)],
                                                        reference=ref_counts[edges.index(lo)])
                                       for lo in required}
            del result["files"]
            return result

        for eps, value in runner.EPS.items():
            a, b = eps+"-s62", eps+"-s123"
            row = compare(a, b)
            row.update(old.compare(points[a], points[b], LENGTH, float(value)))
            for key, limit in limits.items():
                checks[eps+"_"+key] = row[key] <= limit
            checks[eps+"_power"] = all(band["passed"] for band in row["bands"])
            timing[eps] = row
        for key in ("eps010-s62", "eps010-s123"):
            extra[key] = compare("refined", key)
            extra[key].update(old.compare(points["refined"], points[key], LENGTH, 0.01))
        velocity_norm = rms(vectors(points[BASE], "v"))
        for fine, coarse, npairs, nactive in COHORTS:
            support = 2.8*float(runner.EPS[coarse])
            pairs = list(neighbours(catalogue, support))
            active = np.zeros(len(catalogue), dtype=bool)
            for i, j, _, _ in pairs:
                active[i] = active[j] = True
            require(len(pairs) == npairs and active.sum() == nactive, "initial cohort")
            study = dict(support=support, pairs=len(pairs), particles=int(active.sum()))
            changes = {}
            for steps in (62, 123):
                a, b = (s+"-s"+str(steps) for s in (fine, coarse))
                row = compare(a, b)
                dx, dv = changes[steps] = delta(points[a], points[b])
                row.update(position=summarize(dx, active, 0.01),
                           velocity=summarize(dv, active, velocity_norm))
                study[str(steps)] = row
            study["clock_difference"] = cross_clock(changes[62], changes[123])
            response[fine+"_minus_"+coarse] = study
    return dict(binary=BINARY, source=SOURCE, protocol=old.PROTOCOL, window=old.WINDOW,
                endpoints={k: v["files"][FILES[2]] for k, v in records.items()},
                limits=limits, drift=drift, clock=timing, old_clock=extra,
                velocity_norm=velocity_norm, response=response, checks=checks, passed=all(checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("previous", type=Path)
    parser.add_argument("--packets", type=Path, help="unpack KEY/endpoint.tar.gz into fresh native dirs")
    args = parser.parse_args()
    require(old.digest(args.initial) == SOURCE, "wrong initial")
    if args.packets:
        for key, row in inventory(HERE/"rows").items():
            late_packets.unpack(args.packets/key/"endpoint.tar.gz", args.native/key, row)
    report = review(args.initial, args.native, args.previous)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
