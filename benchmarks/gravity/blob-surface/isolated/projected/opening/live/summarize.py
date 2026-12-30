#!/usr/bin/env python3
"""Check all archived receipts and compare the matched 8³ rotating clouds."""
import gzip
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
PROJECTED = HERE.parent.parent
BASE = PROJECTED.parent.parent
sys.path.insert(0, str(HERE.parent))
import check
from check import LIMIT, audit, iso, require, specific
import contrast
import replay as frozen
from replay import digest, packet, read

SOURCE = "b2260592037770afb40e9ea65333f1f9c1e84b69"
DRIVER = "8ff7e4aedecbe3c4e0013fab1d87efe3ccee2a17"
MANIFEST = "cfd7e11c6f236bbc85d762b11130ce960a80ead02d4082babbd584a4268082eb"
CASES = {f"{s}-{r}-8": (s, r) for s in ("guide", "zero") for r in ("plus", "minus")}


def evidence():
    require(digest(HERE / "runs.json") == MANIFEST, "live manifest")
    meta = read(HERE / "runs.json")
    rust, reader = (read(HERE / f"{test}.json") for test in ("rust", "reader"))
    require(meta["source"] == rust["source"] == SOURCE
            and meta["driver"] == reader["source"] == DRIVER, "code identity")
    prior = [HERE / "reader.json", HERE / "rust.json", PROJECTED / "results.json",
             PROJECTED.parent / "torque/through-64.json", HERE.parent / "runs.json"]
    require(meta["preflight"] == {p.name: digest(p) for p in prior}, "unmatched references")
    methods = rust["controls"]
    require(len(methods) == len({t["args"][4] for t in methods}) == 30
            and len({t["inputs"]["solver"] for t in methods}) == 1, "gas example methods")
    for test in methods:
        packet(test, test["progress"].encode(), "2Gi")
        method = test["args"][4]
        require(test["args"] == ["timeout", "240", "./solver", "--exact", method, "--include-ignored"]
                and f"test {method} ... ok" in test["progress"]
                and "1 passed; 0 failed" in test["progress"]
                and "29 filtered out" in test["progress"], "Rust method")
    paths = [HERE / "check.py", *(PROJECTED / name for name in ("audit.py", "seam.py", "transport.py")),
             BASE / "isolated/isolated.py", BASE / "field/field.py", BASE / "specific.py",
             BASE / "spin.py", BASE / "spin_grid.py", BASE / "check_surface.py"]
    scripts = {p.name: digest(p) for p in paths}
    controls = reader["controls"]
    names = ("inventory", "half", "reconstruction", "capacity", "trace")
    require(len(controls) == len(names), "reader control count")
    for t, name in zip(controls, names):
        packet(t, t["progress"].encode(), "1Gi")
        require(t["args"][-1] == f"test_live.Reader.test_{name}"
                and "Ran 1 test" in t["progress"] and t["progress"].strip().endswith("OK")
                and t["inputs"] == {**scripts, "test_live.py": digest(HERE / "test_live.py")},
                "independent reader")
    jobs = meta["runs"]
    require(jobs.keys() == CASES.keys() and len({r["inputs"]["solver"] for r in jobs.values()}) == 1,
            "four matched histories from one executable")
    all_jobs = methods + controls + list(jobs.values())
    require(len({t["name"] for t in all_jobs}) == 39
            and len({t["image_sha256"] for t in all_jobs}) == 1, "workflow reuse or runtime change")
    parents = dict(frozen.evidence())
    require(all(row["verdict"] == "feasible" for rows in parents.values() for row in rows[1::3]),
            "required half-reduction control")
    for key, job in jobs.items():
        raw = gzip.decompress((HERE / "rows" / (key + ".json.gz")).read_bytes())
        packet(job, raw, "6Gi")
        require(job["args"] == ["timeout", "900", "python3", "-B", "check.py", *CASES[key]]
                and job["inputs"] == dict(scripts, solver=job["inputs"]["solver"]), "case inputs")
        row = json.loads(raw)
        require(row["name"] == "live-" + key[:-2]
                and len(check.records(row["trace"], row["code"] == 0)) == row["accepted"],
                "trace inventory")
        if row["accepted"]:
            old, first = parents["face-" + key][1], row["steps"][0]
            for k, old_key in [("need", "deficit"), ("capacity", "capacity"), ("factor", "factor")]:
                require(abs(first[k] - old[old_key]) < LIMIT, "first parent")
        yield key, row


def measured(row, kinetic, projected):
    require(row["accepted"] == len(row["steps"]) == 32 and row["code"] == 0
            and not row["failed"] and row["passed"], "incomplete live run")
    require(row["initial_sha256"] == kinetic["initial"] == projected["initial"]
            and row["initial_hydro_sha256"] == kinetic["hydro"] == projected["hydro"]
            and max(row["max_initial_pressure_error"], row["max_initial_integral_error"]) < 1e-14,
            "different initial state")
    require(not iso.energy_failures("face", row["energy"])
            and row["max_cell_step_residual"] < LIMIT
            and row["gravity"]["exact_pairs"] == 512*511//2
            and row["gravity"]["epsilon"] == 1/16
            and all(v < LIMIT for k, v in row["gravity"].items() if k.startswith("max_"))
            and row["parity"]["max_mean_drift"] < LIMIT, "work or direct force")
    require(all(v < LIMIT for region in row["regions"].values()
                for k in ("max_step_residual", "cumulative_residual") for v in region[k].values()),
            "subvolume")
    steps = row["steps"]
    for s, logged in zip(steps, check.records(row["trace"], True)):
        require(s["need"] > LIMIT and s["capacity"] - s["need"] == s["min_margin"] > LIMIT
                and s["factor"] == logged[2] and 0 < s["factor"] <= 1
                and abs(s["need"] - logged[0]) < LIMIT
                and abs(s["capacity"] - logged[1]) < LIMIT
                and 0 <= s["witness_error"] < LIMIT and 0 <= s["work_error"] < LIMIT
                and s["raw_impulse"] > 0 and min(s["correction"], s["seam_mass"]) >= 0,
                "step correction")
    thermal, failed = audit.verdict(steps, row["thermal"]["entropy"])
    require(not failed and all(row["thermal"][k] == v for k, v in thermal.items())
            and min(row["thermal"]["min_density"], row["thermal"]["min_pressure"],
                    row["measured"]["min_density"], row["measured"]["min_pressure"]) > 0,
            "thermodynamic checks")
    distortion = math.fsum(s["correction"] for s in steps)/math.fsum(s["raw_impulse"] for s in steps)
    require(distortion == row["impulse_distortion"], "impulse accounting")
    budget = specific.decompose(row["regions"]["core"])
    require(budget == row["budget"], "angular budget")
    values = row["core"]
    delta = {name: {k: values[k]-prior["metrics"][k] for k in contrast.SCALARS}
             for name, prior in (("kinetic", kinetic), ("projected", projected))}
    return dict(initial=kinetic["initial"], hydro=kinetic["hydro"], metrics=values, budget=budget,
                minus=delta, impulse_distortion=distortion, thermal=thermal,
                min_density=row["measured"]["min_density"], min_pressure=row["measured"]["min_pressure"],
                peak_contrast=max(row["density_ratio"]), energy=row["energy"],
                seam_mass=math.fsum(s["seam_mass"] for s in steps),
                min_margin=min(s["min_margin"] for s in steps),
                max_witness_error=max(s["witness_error"] for s in steps),
                max_work_error=max(s["work_error"] for s in steps),
                max_cell_residual=row["max_cell_step_residual"],
                factor_range=[op(s["factor"] for s in steps) for op in (min, max)],
                divergence={k: row["measured"][k] for k in iso.field.DIV})


def review():
    original = read(PROJECTED.parent / "torque/through-64.json")
    projected = read(PROJECTED / "results.json")
    require(original["passed"] and projected["passed"], "prior controls")
    raw = dict(evidence())
    if not all(r["passed"] for r in raw.values()):
        return dict(passed=False, stopped={key: dict(accepted=row["accepted"], failed=row["failed"],
                                                   last=row["trace"][-2:]) for key, row in raw.items()})
    cases = {k: measured(r, original["clocks"]["32"]["cases"][k],
                         projected["clocks"]["32"]["cases"][k]) for k, r in raw.items()}
    reflected = {seed: contrast.reflection(cases[f"{seed}-plus-8"], cases[f"{seed}-minus-8"])
                 for seed in contrast.FIELDS}
    fields = {spin: contrast.paired(cases[f"guide-{spin}-8"], cases[f"zero-{spin}-8"])
              for spin in contrast.SIGNS}
    return dict(passed=all(r["passed"] for r in reflected.values()), cases=cases,
                reflection=reflected, guide_minus_zero=fields)


if __name__ == "__main__":
    report = review()
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
