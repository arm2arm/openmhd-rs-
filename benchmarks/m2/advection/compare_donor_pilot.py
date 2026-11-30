"""Compare complete compact-donor crossings with the paired original F01 outputs."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
from reduce_evolution import need, observe


FIXED = ("n8-fresh-a-fixed-zero", "n16-fresh-a-fixed-zero")
DEFORMING = "n8-original-deforming-zero"
COMOVING = "n8-original-comoving-imposed"
CASES = (*FIXED, DEFORMING, COMOVING)
DIVERGENCE = ("cell_ls", "face_mean", "face_limited")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compare(directory):
    original, candidate = (directory / name for name in ("original", "compact"))
    reports = [json.loads((path / "result.json").read_bytes()) for path in (original, candidate)]
    a, b = (row["selection"] for row in reports)
    n = a["n"]
    left, baseline = observe(original, n)
    right, compact = observe(candidate, n, compact_donor=True)
    need(left[0] == right[0] and left[1] != right[1] and left[4] != right[4], "paired field, distinct executable")
    need(baseline["uuid"] != compact["uuid"] and baseline["complete"] and compact["complete"], "two complete crossings")
    original_id = dict(uuid=baseline["uuid"], source=a["source"], protocol=a["protocol"],
                       result=sha(original / "result.json"), observations=sha(original / "observations.npz"))
    need(b["paired_original"] == original_id, "original frozen at pilot submission")
    motion, mesh, mean = left[0]
    key = f"n{n}-{mesh}-{motion}-{mean}"
    need(key in CASES and a["threads"] == b["threads"] == 2, "registered pilot inputs")
    need(reports[0]["initial_input_sha256"] == reports[1]["initial_input_sha256"] and
         sha(original / "trajectory.jsonl") == sha(candidate / "trajectory.jsonl"), "identical geometry and timestep sequence")
    with np.load(original / "observations.npz", allow_pickle=False) as x, np.load(candidate / "observations.npz", allow_pickle=False) as y:
        for name in ("initial_sites", "initial_centroids", "initial_volumes", "initial_a", "initial_discrete_b",
                     "centroid", "volumes", "point_reference_a", "volume_reference_b"):
            need(np.array_equal(x[name], y[name]), "identical observed cells and reference " + name)
        steady = all(np.array_equal(x[name], y[name]) for name in ("potential", "magnetic"))
        for result, output, raw in zip((baseline, compact), reports, (x, y)):
            error = math.fsum(float(v) * math.dist(i, j) for v, i, j in
                              zip(raw["volumes"], raw["potential"], raw["point_reference_a"])) / math.fsum(raw["volumes"])
            need(math.isclose(error, output["reduced_a_l1"], rel_tol=3e-13, abs_tol=1e-14), "independent potential error")
            result["potential_l1"] = error
            result["gauge_error"] = output["gauge_error"]
    return dict(schema="openmhd-f01-compact-pair-v1", case=key, n=n, mesh=mesh, motion=motion, mean=mean,
                initial_input_sha256=reports[0]["initial_input_sha256"], trajectory=sha(original / "trajectory.jsonl"),
                baseline=baseline, compact=compact, identical_discrete_endpoint=steady,
                original=original_id, candidate=dict(source=b["source"], protocol=b["protocol"], parent=b["parent"],
                                                      binary=b["binary_sha256"], result=sha(candidate / "result.json"),
                                                      observations=sha(candidate / "observations.npz")))


def decide(pairs):
    need(set(pairs) == set(CASES) and all(row["case"] == key for key, row in pairs.items()), "four registered pairs")
    need(all(row["schema"] == "openmhd-f01-compact-pair-v1" for row in pairs.values()), "paired native record schemas")
    need(len({row[role]["uuid"] for row in pairs.values() for role in ("baseline", "compact")}) == 8,
         "eight original workflow identities")
    pins = ("source", "protocol", "parent", "binary")
    need(len({tuple(row["candidate"][p] for p in pins) for row in pairs.values()}) == 1, "one pilot release")
    checks = {}
    for key, row in pairs.items():
        original, compact = row["baseline"], row["compact"]
        checks[f"{key}/per_case"] = original["passed"] is True and compact["passed"] is True
        if key == COMOVING:
            checks[f"{key}/rigid"] = (row["identical_discrete_endpoint"] is True and
                                      original["gauge_error"] == compact["gauge_error"] == 0.)
        else:
            for metric in ("relative_l1", "potential_l1"):
                checks[f"{key}/{metric}"] = compact[metric] < original[metric]
    coarse, medium = (pairs[key]["compact"]["dimensional_rms"] for key in FIXED)
    for name in DIVERGENCE:
        checks[f"fixed_refinement/{name}"] = medium[name] < coarse[name]
    return dict(schema="openmhd-f01-compact-pilot-decision-v1", pilot_passed=all(checks.values()),
                checks=checks, pairs=pairs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("compare", "decide"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "compare":
        decision = compare(args.directory)
    else:
        decision = decide({k: json.loads((args.directory / (k + ".json")).read_bytes()) for k in CASES})
    print(json.dumps(decision, indent=2, sort_keys=True, allow_nan=False))
