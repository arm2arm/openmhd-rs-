#!/usr/bin/env python3
"""Replay the matching, feasibility and stencil error checks on each released grid."""
import argparse
import gzip
import json
import math
from pathlib import Path

import measure
from measure import HERE, LIMIT, PROJECTED, audit, check, iso, require, specific
import summarize as pilot
from summarize import contrast, digest, packet, read

LIVE = PROJECTED / "opening/live"
BASE = PROJECTED.parent.parent
SOURCE = "24ceab22a93a8c8a77576167753e3526eeda0090"
DRIVER = "0d3f2a76eade9fc35a7e1c8ec48635a27f5aa771"
MANIFEST = {
    8: "0ce2e5f94e2e58ed0df70c6e8be91a4655844509d6e2939074095604137f024c",
    16: "30f2a4493f57a65bb70d008d65b3d346ad03988089bd527f1153f8684d1197f2",
}


def inputs():
    files = [HERE / "measure.py", LIVE / "check.py", PROJECTED.parent / "isolated.py",
             *(PROJECTED / name for name in ("audit.py", "seam.py", "transport.py")),
             *(BASE / name for name in ("field/field.py", "spin.py", "spin_grid.py",
                                        "check_surface.py", "specific.py"))]
    return {f.name: digest(f) for f in files}


def controls():
    methods = read(HERE / "rust.json")
    tests = read(HERE / "reader.json")
    require(methods["source"] == SOURCE and tests["source"] == DRIVER, "control source")
    rust, python = methods["controls"], tests["controls"]
    require(len(rust) == len({t["args"][4] for t in rust}) == 33
            and len({t["inputs"]["solver"] for t in rust}) == 1, "Rust inventory")
    for t in rust:
        packet(t, t["progress"].encode(), "2Gi")
        require(t["args"] == ["timeout", "240", "./solver", "--exact", t["args"][4], "--include-ignored"]
                and f'test {t["args"][4]} ... ok' in t["progress"]
                and "1 passed; 0 failed" in t["progress"] and "32 filtered out" in t["progress"],
                "Rust method")
    labels = ["faces", "unequal", "clipped", "unsupported", "no_saving"]
    require(len(python) == len(labels), "reader control count")
    for t, name in zip(python, labels):
        packet(t, t["progress"].encode(), "1Gi")
        require(t["args"][-1] == "test_measure.Reader.test_" + name
                and "Ran 1 test" in t["progress"] and t["progress"].strip().endswith("OK")
                and t["inputs"] == {**inputs(), "test_measure.py": digest(HERE / "test_measure.py")},
                "reader control")
    require(pilot.review() == json.loads(gzip.decompress((LIVE / "paired.json.gz").read_bytes())),
            "half-reduction receipt")
    return rust + python


def inventory(n):
    modes = ["live", "stencil"] if n == 8 else ["stencil"]
    return {f"{m}-{s}-{r}-{n}": [m, s, r, str(n)] for m in modes for s in contrast.FIELDS
            for r in contrast.SIGNS}


def read_grid(n, receipts):
    manifest = HERE / f"runs-{n}.json"
    require(digest(manifest) == MANIFEST[n], "manifest")
    meta = read(manifest)
    prior = [HERE / "reader.json", HERE / "rust.json", PROJECTED / "results.json",
             PROJECTED.parent / "torque/through-64.json", LIVE / "paired.json.gz"]
    if n == 16:
        prior.append(HERE / "coarse.json")
    require(meta["source"] == SOURCE and meta["driver"] == DRIVER
            and meta["preflight"] == {p.name: digest(p) for p in prior}, "unmatched references")
    jobs = meta["runs"]
    require(jobs.keys() == inventory(n).keys(), "missing case")
    receipts.extend(jobs.values())
    require(len({t["name"] for t in receipts}) == len(receipts)
            and len({t["image_sha256"] for t in receipts}) == 1, "duplicate job or runtime")
    require(len({t["inputs"]["solver"] for t in receipts if "measure.py" in t["inputs"]
                 and "solver" in t["inputs"]}) == 1, "different executable")
    for key, args in inventory(n).items():
        job = jobs[key]
        body = gzip.decompress((HERE / "rows" / (key + ".json.gz")).read_bytes())
        packet(job, body, "6Gi")
        require(job["args"] == ["timeout", "1800", "python3", "-B", "measure.py", *args]
                and job["inputs"] == dict(inputs(), solver=job["inputs"]["solver"]), "case inputs")
        row = json.loads(body)
        require(row["name"] == "-".join(args[:3])
                and len(check.records(row["trace"], row["code"] == 0)) == row["accepted"],
                "trace inventory")
        if args[0] == "live":
            original = json.loads(gzip.decompress((LIVE / "rows" / (key[5:] + ".json.gz")).read_bytes()))
            require(all(row[k] == original[k] for k in ("trace", "sha256", "work_sha256", "stdout_sha256")),
                    "prior streams or trace changed")
        yield key, row


def measured(row, kinetic, projected, n):
    require(row["accepted"] == len(row["steps"]) == 32 and row["code"] == 0
            and not row["failed"] and row["passed"], "incomplete run")
    require(row["initial_sha256"] == kinetic["initial"] == projected["initial"]
            and row["initial_hydro_sha256"] == kinetic["hydro"] == projected["hydro"]
            and max(row["max_initial_pressure_error"], row["max_initial_integral_error"]) < 1e-14,
            "different initial state")
    require(not iso.energy_failures("face", row["energy"])
            and row["max_cell_step_residual"] < LIMIT
            and row["gravity"]["exact_pairs"] == n**3*(n**3-1)//2
            and row["gravity"]["epsilon"] == 1/16
            and all(v < LIMIT for k, v in row["gravity"].items() if k.startswith("max_"))
            and row["parity"]["max_mean_drift"] < LIMIT, "work or direct force")
    require(all(v < LIMIT for region in row["regions"].values()
                for k in ("max_step_residual", "cumulative_residual") for v in region[k].values()),
            "subvolume")
    steps = row["steps"]
    for s, logged in zip(steps, check.records(row["trace"], True)):
        require(s["need"] > LIMIT and s["capacity"] - s["need"] == s["min_margin"] > LIMIT
                and s["factor"] == logged[2] and s["factor"] > 0
                and abs(s["need"] - logged[0]) < LIMIT
                and abs(s["capacity"] - logged[1]) < LIMIT
                and 0 <= s["witness_error"] < LIMIT and 0 <= s["work_error"] < LIMIT
                and s["raw_impulse"] > 0 and min(s["correction"], s["seam_mass"]) >= 0,
                "step correction")
        require(min(s[k] for k in ("actual_opening", "actual_closing")) >= 0
                and min(s[k] for k in ("raw_opening", "raw_closing")) > 0, "relative error")
        if row["name"].startswith("stencil-"):
            require(math.sqrt(s["actual_opening"]) < LIMIT and 0 <= s["contacts"] <= 3*n*n, "stencil")
    thermal, failed = audit.verdict(steps, row["thermal"]["entropy"])
    require(not failed and all(row["thermal"][k] == v for k, v in thermal.items())
            and min(row["thermal"]["min_density"], row["thermal"]["min_pressure"],
                    row["measured"]["min_density"], row["measured"]["min_pressure"]) > 0,
            "thermodynamic checks")
    def total(key):
        return math.fsum(s[key] for s in steps)
    ratio = math.sqrt((total("actual_opening") + total("actual_closing")) /
                      (total("raw_opening") + total("raw_closing")))
    distortion = total("correction") / total("raw_impulse")
    require(distortion == row["impulse_distortion"], "impulse accounting")
    budget = specific.decompose(row["regions"]["core"])
    require(budget == row["budget"], "angular budget")
    return dict(initial=kinetic["initial"], hydro=kinetic["hydro"], metrics=row["core"], budget=budget,
                impulse_distortion=distortion, thermal=thermal, stencil_mismatch=ratio,
                opening_mismatch=math.sqrt(total("actual_opening") / total("raw_opening")),
                closing_mismatch=math.sqrt(total("actual_closing") / total("raw_closing")),
                contacts=sum(s["contacts"] for s in steps) if steps[0]["contacts"] is not None else None,
                min_density=row["measured"]["min_density"], min_pressure=row["measured"]["min_pressure"],
                peak_contrast=max(row["density_ratio"]), energy=row["energy"], seam_mass=total("seam_mass"),
                min_margin=min(s["min_margin"] for s in steps),
                max_witness_error=max(s["witness_error"] for s in steps),
                max_opening_error=math.sqrt(max(s["actual_opening"] for s in steps)),
                max_work_error=max(s["work_error"] for s in steps),
                max_cell_residual=row["max_cell_step_residual"],
                factor_range=[op(s["factor"] for s in steps) for op in (min, max)],
                divergence={k: row["measured"][k] for k in iso.field.DIV})


def review(last):
    prior = read(PROJECTED.parent / "torque/through-64.json")["clocks"]["32"]["cases"]
    projected = read(PROJECTED / "results.json")["clocks"]["32"]["cases"]
    jobs, cases, reflection, fields = controls(), {}, {}, {}
    for n in (8, 16):
        raw = dict(read_grid(n, jobs))
        if not all(r["passed"] for r in raw.values()):
            return dict(passed=False, stopped={k: dict(accepted=r["accepted"], failed=r["failed"],
                                                       last=r["trace"][-2:]) for k, r in raw.items()})
        for key, row in raw.items():
            name = key.split("-", 1)[1]
            cases[key] = measured(row, prior[name], projected[name], n)
        for mode in {k.split("-")[0] for k in raw}:
            for field in contrast.FIELDS:
                a, b = [cases[f"{mode}-{field}-{s}-{n}"] for s in contrast.SIGNS]
                reflection[f"{mode}-{field}-{n}"] = contrast.reflection(a, b)
            for spin in contrast.SIGNS:
                a, b = [cases[f"{mode}-{s}-{spin}-{n}"] for s in contrast.FIELDS]
                fields[f"{mode}-{spin}-{n}"] = contrast.paired(a, b)
        passed = all(r["passed"] for r in reflection.values())
        report = dict(passed=passed, cases=cases, reflection=reflection, guide_minus_zero=fields)
        if not passed or n == last:
            return report
        coarse = gzip.decompress((HERE / "coarse.json.gz").read_bytes())
        packet(read(HERE / "coarse.json"), coarse, "1Gi")
        require(json.loads(coarse) == report, "coarse gate")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("last", type=int, choices=MANIFEST)
    report = review(cli.parse_args().last)
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    raise SystemExit(0 if report["passed"] else 1)
