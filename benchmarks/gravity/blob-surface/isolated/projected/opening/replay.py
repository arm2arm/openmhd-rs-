#!/usr/bin/env python3
"""Verify the stored outputs and summarize the three independent step choices."""
from collections import Counter
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
PROJECTED = HERE.parent
sys.path.insert(0, str(PROJECTED))
import capacity
from case import STREAMS, check, digest, read, require

SOURCE = "2dd890557f2eab542eb56cb553649bb350799106"
DRIVER = "6e2e5381974f869010127eafa131eebb39c1681e"
MANIFEST = "2ff63aa0e0d581212036864d6c08d79ad96090cbdcffc792424d4788427d7bb9"
FRACTIONS = (0., .5, 1.)
TESTS = [
    "opening::tests::reciprocal_opening",
    "opening::tests::signed_transport",
    "tests::finite_cube_has_no_periodic_images_or_self_force",
    "tests::heun_work_closes_the_pair_energy",
    "tests::magnetic_step_exchanges_gas_and_potential_energy",
    "tests::isolated_options_are_closed",
]


def packet(metadata, body, memory):
    receipt = metadata["receipt"].splitlines()
    require(metadata["cpu"] == metadata["threads"] == 1
            and metadata["memory"] == memory, "REANA request")
    require("status 0" in receipt and receipt[0] == metadata["start"]
            and receipt[-3] == metadata["end"], "REANA exit")
    output = sha256(body).hexdigest()
    require(output == metadata["output_sha256"] and receipt[-1] == output + "  progress",
            "output digest")
    for item, value in metadata["inputs"].items():
        require(value + "  " + item in receipt, "input digest")


def evidence():
    require(digest(HERE / "runs.json") == MANIFEST, "measurement manifest")
    meta = read(HERE / "runs.json")
    controls = read(HERE / "controls.json")
    require(meta["source"] == controls["source"] == SOURCE and meta["driver"] == DRIVER,
            "source")
    require(digest(HERE / "controls.json") == meta["controls_sha256"], "control provenance")
    jobs = controls["controls"]
    require(len(jobs) == len(TESTS), "control count")
    for record, test in zip(jobs, TESTS):
        method = "isolated::" + test
        packet(record, record["progress"].encode(), "2Gi")
        require(record["args"] == ["timeout", "120", "./solver", "--exact", method, "--nocapture"]
                and f"test {method} ... ok" in record["progress"]
                and "test result: ok. 1 passed; 0 failed" in record["progress"], "control")
    original = capacity.review()
    runs = meta["runs"]
    require(sorted(runs) == sorted(original) and len(runs) == 8, "eight trajectories")
    require(len({x["inputs"]["solver"] for x in jobs}) == 1
            and len({x["inputs"]["solver"] for x in runs.values()}) == 1, "executables")
    all_jobs = jobs + list(runs.values())
    require(len({x["name"] for x in all_jobs}) == 14, "workflow reuse")
    require(len({x["image_sha256"] for x in all_jobs}) == 1, "inconsistent runtime")
    inputs = {k: digest(PROJECTED / k) for k in
              ("capacity.json", "deficit.json", "transport.py", "seam.py")}
    entropy = PROJECTED.parent / "entropy" / "results.json"
    inputs.update({"case.py": digest(HERE / "case.py"), "entropy.json": digest(entropy)})
    previous = read(entropy)["cases"]
    deficit = read(PROJECTED / "deficit.json")["values"]
    prior = read(PROJECTED / "capacity.json")["values"]
    for key, record in runs.items():
        raw = gzip.decompress((HERE / "rows" / (key + ".json.gz")).read_bytes())
        packet(record, raw, "6Gi")
        require(record["args"] == ["timeout", "900", "python3", "-B", "case.py", key]
                and record["inputs"] == dict(inputs, solver=record["inputs"]["solver"]),
                "measurement command or inputs")
        case = json.loads(raw)
        require(case["key"] == key and case["original"] == previous[key]["workflow"]
                and case["identity"] == {p: previous[key][k] for p, k in STREAMS.items()},
                "unmodified parent history")
        parents = case["checkpoints"]
        require(len(set(parents)) == len(parents) == 32
                and all(re.fullmatch("[0-9a-f]{64}", s) for s in parents), "parent inventory")
        rows = case["rows"]
        require(len(rows) == 96, "probe inventory")
        for i, row in enumerate(rows):
            j = i // 3
            require(row["j"] == j + 1 and row["t"] == FRACTIONS[i % 3], "probe order")
            check(row, rows[j * 3], deficit[key][j], prior[key][j])
        yield key, rows


def summary(rows):
    raw = rows[::3]
    table = []
    for i, fraction in enumerate(FRACTIONS):
        trial = rows[i::3]
        sums = {field: math.fsum(r[field] for r in trial) for field in (
            "opening", "closing", "work", "deficit", "capacity", "seam_l1", "inward_l1",
            "other_l1", "seam_work", "inward_work", "other_work")}
        diffs = {"delta_" + field: math.fsum(r[field] - b[field] for r, b in zip(trial, raw))
                 for field in ("opening", "closing", "work", "deficit")}
        transport = [abs(math.fsum(r[k] for k in ("seam_work", "inward_work", "other_work"))
                         - (r["work"] - b["work"])) for r, b in zip(trial, raw)]
        maxima = {"max_" + k: max(r[k] for r in trial) for k in
                  ("energy_residual", "impulse_residual", "mass_residual")}
        minima = {k: min(r[k] for r in trial) for k in ("min_density", "min_pressure")}
        factors = [r["factor"] for r in trial if r["factor"] is not None]
        table.append(dict(t=fraction, counts=dict(Counter(r["verdict"] for r in trial)),
                          excluded_steps=[r["j"] for r in trial if r["verdict"] == "excluded"],
                          overshoot_steps=[r["j"] for r in trial if r["verdict"] == "overshoot"],
                          factor_range=[min(factors), max(factors)] if factors else None,
                          changed=dict(Counter(b["verdict"] + " -> " + r["verdict"]
                                               for r, b in zip(trial, raw))),
                          max_transport_residual=max(transport),
                          max_witness_error=max((r["error"] or 0.) for r in trial),
                          min_margin=min(r["margin"] for r in trial),
                          min_deficit=min(r["deficit"] for r in trial),
                          **sums, **diffs, **maxima, **minima))
    return table


def review():
    cases = dict(evidence())
    parity = {}
    original = {"work": 0., "deficit": 0., "capacity": 0.}
    prior_work = read(PROJECTED / "deficit.json")["values"]
    prior_capacity = read(PROJECTED / "capacity.json")["values"]
    for key, rows in cases.items():
        for i, raw in enumerate(rows[::3]):
            previous = dict(work=prior_work[key][i][1], deficit=prior_work[key][i][3],
                            capacity=prior_capacity[key][i][2])
            for name in previous:
                original[name] = max(original[name], abs(raw[name] - previous[name]))
        if "-minus-" not in key:
            continue
        other = cases[key.replace("-minus-", "-plus-")]
        # Record differences, without imposing a spin-symmetry assumption.
        parity[key] = dict(
            changed_verdicts=sum(a["verdict"] != b["verdict"] for a, b in zip(rows, other)),
            max_abs_difference={k: max(abs(a[k] - b[k]) for a, b in zip(rows, other))
                                for k in ("deficit", "capacity", "work", "seam_l1",
                                          "inward_l1", "other_l1")})
    return dict(cases={k: summary(v) for k, v in cases.items()}, spin=parity,
                max_baseline_error=original)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
