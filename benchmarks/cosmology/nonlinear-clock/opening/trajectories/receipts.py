"""Verify the frozen solver, initial states, controls and endpoint manifests."""
import json
import sys

import driver as d
from driver import BASE, HERE, require

PRIOR = BASE / "softening/trajectories"
sys.path[:0] = [str(PRIOR), str(HERE.parent)]
import review as soft
import review_opening as static

CONTROLS = ("inventory", "shared_direct", "synchronization", "force", "clock",
            "schema", "receipt_identity", "packet")
SCRIPTS = [HERE/"driver.py", BASE/"adaptive_run.py", BASE/"softening/softening_case.py"]
GROUPS = {"early": "oat27e", "late": "oat27l"}


def read(path):
    return json.loads(path.read_bytes())


def prerequisites():
    static_report = HERE.parent/"results.json"
    previous = PRIOR/"results.json"
    pins = dict(static=d.early.digest(static_report), trajectories=d.early.digest(previous))
    require(pins == {
        "static": "6c88295ac516202e9ed5a7972e9d006830e4fff7162da33c8b5e94cd69b3e21c",
        "trajectories": "c8274ff842ded21ed73e3988a649f30f93b43275d819e008b41fc4d68785fc58",
    }, "prerequisite digests")
    opening = static.review(HERE.parent/"rows")
    require(json.loads(json.dumps(opening)) == read(static_report) and opening["engineering_checks_passed"]
            and static.EPOCHS["initial"][1] == d.early.SOURCE
            and static.EPOCHS["epoch3"][1] == d.late.SOURCE, "static opening review")
    prior = read(previous)
    direct = soft.inventory(PRIOR/"rows")
    require(prior["prerequisites"] == soft.prerequisites()
            and prior["passed"] and all(prior["checks"].values()) and len(direct) == 6
            and prior["source"] == d.late.SOURCE and prior["binary"] == d.early.SOLVER == d.late.BINARY
            and all(prior["endpoints"][key] == row["files"][d.FILES[2]] for key, row in direct.items()),
            "late reference controls")
    controls = HERE/"controls"
    meta = read(controls/"provenance.json")
    require(meta["revision"] == "389a9d4808d59a029d9d259f835cedefae873f4c", "control revision")
    soft.controls(controls, meta["runs"], CONTROLS, "test_opening.py", "Opening",
                  [*SCRIPTS, HERE/"test_opening.py"])
    for key, job in meta["runs"].items():
        require(job["group"] == "oat27p" and job["name"] == "om26-oat27p-"+key.replace("_", "-")+".1",
                "control workflow")
    pins["controls"] = d.early.digest(controls/"provenance.json")
    require(pins["controls"] == "55f0b1375e1af6f4ca5533ec50bbb31eb729c669a7c5732a69ae23ec99e9a823",
            "changed control manifest")
    return pins, direct


def inventory(stage):
    folder = HERE/stage
    meta = read(folder/"provenance.json")
    previous = read(PRIOR/"rows/provenance.json")
    require({k: v for k, v in meta.items() if k != "runs"} ==
            {k: v for k, v in previous.items() if k != "runs"}, "release metadata")
    require(set(meta["runs"]) == {k for k in d.CASES if d.stage(k) == stage}, "case inventory")
    records = {}
    for key, job in meta["runs"].items():
        # The launcher writes the solver and input first, before the Python sources.
        inputs = {"solver": d.late.BINARY, "initial.csv": d.setup(key)[2]}
        inputs.update({script.name: d.early.digest(script) for script in SCRIPTS})
        require(job["inputs"] == inputs and job["args"] == ["python3", "-B", "driver.py", key]
                and job["command_sha256"] == static.command_digest(job["args"], inputs, 8)
                and job["image_sha256"] == static.IMAGE
                and job["cpu"] == job["threads"] == 8 and job["memory"] == "20Gi"
                and job["group"] == GROUPS[stage] and job["name"] == f"om26-{GROUPS[stage]}-{key}.1",
                f"{key} staging")
        records[key] = d.receipt(key, json.loads(soft.archived_stdout(folder, key, job)))
    return records
