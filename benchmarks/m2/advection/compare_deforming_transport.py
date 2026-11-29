"""Compare two complete F01 crossings on the same deforming trajectory."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np

from reduce_evolution import BLENDED_UPWIND_POINT, need, observe
from reduce_fourier_modes import modes


def sha(body):
    return hashlib.sha256(body).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def compare(config):
    checked = {}
    for role, profile in (("original", None), ("candidate", BLENDED_UPWIND_POINT)):
        folder = Path(role)
        result = read(folder / "result.json")
        expected = config["endpoints"][role]
        family, quantities = observe(folder, config["n"], transport=profile)
        need(family[0] == tuple(config["family"]) == ("deforming", "fresh-a", "zero")
             and family[1:3] == (expected["source"], expected["protocol"])
             and quantities["uuid"] == expected["uuid"] and quantities["complete"] is True
             and sha((folder / "result.json").read_bytes()) == expected["result_sha256"]
             and sha((folder / "observations.npz").read_bytes()) == expected["observations_sha256"],
             "original source, archived body and complete crossing " + role)
        with np.load(folder / "observations.npz", allow_pickle=False) as raw:
            volume = raw["volumes"]
            residual = math.fsum(float(v) * math.dist(a, b) for v, a, b in
                                 zip(volume, raw["potential"], raw["point_reference_a"])) / math.fsum(volume)
            need(math.isclose(residual, result["reduced_a_l1"], rel_tol=3e-13, abs_tol=1e-14),
                 "recomputed centroid potential error")
            quantities.update(potential_l1=residual,
                              spectral=modes(raw["centroid"], volume, raw["potential"], raw["point_reference_a"], 1.))
        checked[role] = quantities

    original, candidate = Path("original"), Path("candidate")
    old, new = (read(p / "result.json") for p in (original, candidate))
    need(checked["original"]["uuid"] != checked["candidate"]["uuid"]
         and old["native_output_sha256"] != new["native_output_sha256"]
         and new["selection"]["geometry"] == "single-tessellation-v1",
         "distinct compared methods and checked tessellation profile")
    journal = (candidate / "trajectory.jsonl").read_bytes()
    need(journal == (original / "trajectory.jsonl").read_bytes()
         and new["initial_input_sha256"] == old["initial_input_sha256"],
         "same initial data, tessellation epochs and accepted/retried step history")
    with np.load(original / "observations.npz", allow_pickle=False) as left, \
         np.load(candidate / "observations.npz", allow_pickle=False) as right:
        for name in ("initial_sites", "initial_centroids", "initial_volumes", "initial_a", "initial_discrete_b",
                     "centroid", "volumes", "point_reference_a", "volume_reference_b"):
            need(np.array_equal(left[name], right[name]), "same independent reference data " + name)
    return dict(schema="openmhd-f01-deforming-transport-comparison-v1", selection=config,
                initial_input_sha256=new["initial_input_sha256"], trajectory_sha256=sha(journal), **checked)


if __name__ == "__main__":
    selection = read(Path("review.json"))
    print(json.dumps(compare(selection), indent=2, sort_keys=True, allow_nan=False))
