"""Recompute the high-redshift and late mixed-clock prerequisites from the native packets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

import history as h
import decision
import adaptive_packets

PRIOR = h.HERE.parent/"trajectories"
sys.path.insert(0, str(PRIOR))
import review as reference

require = h.require
digest = h.base.digest
old = reference.old
SHARED = "c8274ff842ded21ed73e3988a649f30f93b43275d819e008b41fc4d68785fc58"
SCRIPTS = [h.HERE/"history.py", h.HERE.parents[1]/"adaptive_run.py"]
TESTS = ["scales", "epochs", "configuration", "late_clock", "square", "inventory"]


def prerequisites():
    shared = json.loads((PRIOR/"results.json").read_bytes())
    require(digest(PRIOR/"results.json") == SHARED and shared["passed"] is True
            and all(shared["checks"].values()) and shared["source"] == h.LATE
            and shared["binary"] == h.base.SOLVER and shared["limits"] == decision.LIMITS
            and shared["prerequisites"] == reference.prerequisites(), "changed shared-step controls")
    require(set(adaptive_packets.receipts(True)) == set(h.base.CASES), "early controls")
    folder = h.HERE/"controls"
    runs = json.loads((folder/"provenance.json").read_bytes())["runs"]
    reference.controls(folder, runs, TESTS, "test_history.py", "History",
                       [*SCRIPTS, h.HERE/"decision.py", h.HERE/"test_history.py"])
    records = reference.inventory(PRIOR/"rows")
    require(all(shared["endpoints"][key] == r["files"]["particles-0001.csv"]
                for key, r in records.items()), "shared reference endpoints")
    return {tag+"-s123": records[tag+"-s123"] for tag in h.EPS}


def inventory(stage, keys):
    folder = h.HERE/stage
    meta = json.loads((folder/"provenance.json").read_bytes())
    require(meta["revision"] == reference.REVISION and meta["binaries"] == {"cosmology-box": h.base.SOLVER}
            and set(meta["runs"]) == set(keys), stage+" build or run inventory")
    initial = h.LATE if stage == "late" else h.base.SOURCE
    inputs = {p.name: digest(p) for p in SCRIPTS}
    inputs.update({"solver": h.base.SOLVER, "initial.csv": initial})
    rows = {}
    for key, job in meta["runs"].items():
        r = json.loads(reference.archived_stdout(folder, key, job))
        epochs, steps = h.schedule(stage, key)
        require(job["inputs"] == inputs and job["args"] == ["python3", "-B", "history.py", stage, key]
                and job["threads"] == job["cpu"] == 8 and job["memory"] == "20Gi"
                and r["case"] == key and r["stage"] == stage and r["binary"] == h.base.SOLVER
                and r["initial"] == initial and r["command"] == h.arguments(stage, key)
                and r["epochs"] == list(epochs) and r["steps"] == list(steps)
                and set(r["files"]) == set(h.files(stage)), stage+" "+key)
        rows[key] = r
    return rows


def replay(folder, stage, key, r):
    native = folder/stage/key
    require(json.loads((native/"receipt.json").read_bytes()) == r
            and all(digest(native/f) == sha for f, sha in r["files"].items()), key+" native files")
    audit = json.loads(json.dumps(h.audit(native, stage, key), allow_nan=False))
    require(all(r[k] == value for k, value in audit.items()), key+" clock or particles")


def compare(folder, start, shared):
    references = prerequisites()
    require(digest(start) == h.LATE, "late input")
    initial = old.read_particles(start, old.WINDOW, 1.)
    early = inventory("early", h.CASES)
    late = inventory("late", h.CASES)
    points = {k: reference.particles(shared, k, row, initial) for k, row in references.items()}
    for key in h.CASES:
        replay(folder, "early", key, early[key])
        replay(folder, "late", key, late[key])
        state = old.read_particles(folder/"late"/key/"particles-0001.csv", old.WINDOW, reference.END)
        require(all(np.array_equal(initial[k], state[k]) for k in ("id", "mass")), "catalogue")
        points[key] = state

    plan = old.protocol()
    records = {**references, **late}
    comparisons = {}
    with tempfile.TemporaryDirectory() as temp:
        cache = Path(temp)

        def extract(key):
            old.extract(points[key], cache/(key+".npz"), records[key])

        with ThreadPoolExecutor(4) as pool:
            list(pool.map(extract, points))
        baselines = {k: old.structure(cache, k, dict(r), None, plan) for k, r in references.items()}
        for key, record in late.items():
            ref = key.split("-")[0]+"-s123"
            eps, cap, eta = h.CASES[key]
            dx, dv = reference.delta(points[key], points[ref])
            clock = record["clock"]
            row = dict(files=record["files"], reference=ref, softening=eps, cap=cap, eta=eta,
                       steps=clock["steps"], mixed=clock["mixed_steps"], highest_bin=clock["highest_bin"],
                       pair_kicks=clock["total_pair_kicks"], position_rms_over_softening=reference.rms(dx)/eps,
                       relative_velocity_rms=reference.rms(dv)/reference.rms(reference.vectors(points[ref], "v")),
                       position_rms=reference.rms(dx), velocity_rms=reference.rms(dv))
            old.structure(cache, key, row, baselines[ref], plan)
            del row["files"]
            comparisons[key] = row
    checks, released = decision.release(early, comparisons)
    return dict(binary=h.base.SOLVER, shared=SHARED, initial=h.LATE,
                protocol=old.PROTOCOL, limits=decision.LIMITS, checks=checks, released=released,
                early={k: r["clock"] for k, r in early.items()}, late=comparisons,
                endpoints={k: r["files"]["particles-0001.csv"] for k, r in records.items()},
                momentum={s: {k: r["momentum_error"] for k, r in rows.items()}
                          for s, rows in (("early", early), ("late", late))},
                manifests={s: digest(h.HERE/s/"provenance.json") for s in ("controls", "early", "late")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("folder", "initial", "shared"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    try:
        result = compare(args.folder, args.initial, args.shared)
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
        parser.error(str(exc))
    sys.exit(0 if all(result["released"].values()) else 1)
