#!/usr/bin/env python3
"""Verify the repeated kinetic histories and contrast the two fields, spins and clocks."""
import argparse
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import re
import sys

import torque
from torque import LIMIT, PARTS, STAGES, TERMS, require
import contrast
import pairs
import specific


HERE = Path(__file__).resolve().parent
OLD = HERE.parent
SOURCE = "21c58125a49eabb6bfffe88e9973b402da421a49"
SOLVER = "bcfaa30bc60630fa41fc4953e202c289946aaf16458071f093fec0190499e106"
PRIOR = "60fd488c373be380c2e25a93243ba9135863649a0af130d11d070e61a95d2735"
NATIVE = ("sha256", "work_sha256", "stdout_sha256")
CLOCKS = (32, 64)


def inventory():
    return {f"{seed}-{spin}-{n}": (seed, spin, n)
            for seed in pairs.SEEDS for spin in pairs.SIGNS for n in pairs.GRIDS}


def command(seed, spin, n, steps):
    args = f"{seed} {spin} {n} {steps}"
    return ["bash", "-ec",
            f"timeout 1800 ./solver --torque {args} --surface record.faces "
            "--work work.txt --momentum torque.txt > solver.txt && "
            f"timeout 1800 python3 -B torque.py {args} solver.txt record.faces work.txt torque.txt"]


def packet(job, raw, inputs, args):
    seed, spin, n, steps = args
    group = {32: "tq27a", 64: "tq27b"}[steps]
    removed = job["trailing_lfs_removed"]
    require(job["name"] == f"om26-{group}-{seed}-{spin}-{n}.1" and job["group"] == group
            and job["args"] == command(*args) and job["inputs"] == inputs
            and job["return_code"] == 0 and job["cpu"] == job["threads"] == 1
            and job["memory"] == "6Gi" and job["resources"][:2] == ["x86_64", "1"]
            and job["resources"][-1] == "6442450944" and removed in (0, 1)
            and sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw+b"\n"*removed).hexdigest() == job["output_sha256"], "torque receipt")
    row = json.loads(raw)
    require(pairs.finite(row), "nonfinite torque history")
    return row


def prior_identity(row, previous, steps):
    for k in ("initial_sha256", "initial_hydro_sha256", "sha256", "work_sha256",
              "stdout_sha256", "momentum_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", row[k]), k)
    require(all(row[k] == previous[k] for k in ("initial_sha256", "initial_hydro_sha256")),
            "changed rotating seed")
    if steps == 32:
        require(all(row[k] == previous[k] for k in NATIVE), "changed native kinetic history")
        # Identical input streams must also yield the same previous physical diagnostics.
        require(all(row[k] == v for k, v in previous.items()
                    if k not in ("schema", "seed_absolute_limit", "exposure_relative_limit",
                                 "stdout_relative_limit")), "changed kinetic reduction")


def audit_split(split, core, seed, n, steps):
    stages = split["stages"]
    require(set(stages) == set(STAGES) and set(split["kicks"]) == {"opening", "closing"},
            "missing stages or gravity kicks")
    for stage in stages.values():
        counts, weights = stage["branches"], stage["omega"]
        require(counts.keys() == weights.keys() and sum(counts.values()) == 3*n**3*steps
                and all(type(v) is int and v > 0 for v in counts.values())
                and 0 <= stage["max_rate_error"] <= torque.RATE_LIMIT, "stage coverage")
        for branch, (lo, hi) in weights.items():
            require(0 <= lo <= hi <= 1, "weight range")
            for w in (lo, hi):
                torque.sample([branch, str(w)]+["0"]*15, (0.,)*3, 0, 1, seed == "guide")
        angles = stage["integrated"]
        require(set(angles) == set(PARTS) and all(set(v) == set(TERMS) for v in angles.values()),
                "integrated component inventory")
        if seed == "zero":
            require(all(v["magnetic_pressure"] == v["tension"] == 0 for v in angles.values()),
                    "zero-field angular transfer")
    require(torque.reconcile(stages, split["kicks"], core) == split, "split does not replay")


def case(row, previous, seed, spin, n, steps):
    require(row["schema"] == "blob-torque-v1" and row["name"] == f"kinetic-{seed}-{spin}"
            and row["rule"] == "kinetic" and row["field_mode"] == seed and row["spin"] == spin
            and row["side"] == n and row["cells"] == n**3 and row["faces_per_step"] == 3*n**3
            and row["steps"] == steps and row["dt"] == 1/(8*steps) and row["time"] == 1/8
            and row["limit"] == LIMIT and row["rate_limit"] == torque.RATE_LIMIT
            and row["passed"] is True and row["failed"] == [], "torque case identity or verdict")
    prior_identity(row, previous, steps)
    core = row["regions"]["core"]
    require(core["cells"] == (n//4)**3 and core["boundary_faces"] == 6*(n//4)**2
            and min(row["thermal"]["min_pressure"], row["thermal"]["min_density"]) > 0,
            "volume or positivity")
    m, e, prediction = row["core"], row["energy"], row["maxwell"]
    for k, ratio in zip(("mass", "lz", "specific_lz"), contrast.SCALARS):
        require(isclose(core["final"][k]/core["initial"][k], m[ratio], rel_tol=1e-13),
                "endpoint ratio "+k)
    require(isclose(e["final_gas"]-e["initial_gas"]+e["final_u"]-e["initial_u"],
                    e["last_defect"], abs_tol=1e-13, rel_tol=0), "gas and potential energy")
    require(prediction["initial"] == 0 and prediction["slope"] == prediction["first"]/row["dt"]
            and prediction["analytic"] == previous["maxwell"]["analytic"], "sampled torque")
    split = row["torque"]
    audit_split(split, core, seed, n, steps)
    return dict(budget=specific.decompose(core), metrics=m, initial=row["initial_sha256"],
                hydro=row["initial_hydro_sha256"], digests={k: row[k] for k in (*NATIVE, "momentum_sha256")},
                energy_defect=e["last_defect"], sampled=prediction, split=split)


def difference(a, b):
    """Signed changes, including every contribution in each wall class."""
    new, old = a["split"], b["split"]
    terms = {k: v-old["terms"][k] for k, v in new["terms"].items()}
    walls = {p: {k: new["integrated"][p][k]/new["scale"]-old["integrated"][p][k]/old["scale"]
                 for k in TERMS} for p in PARTS}
    actual = new["measured"]-old["measured"]
    require(abs(fsum(terms.values())-actual) < 2*LIMIT and
            all(abs(fsum(w[k] for w in walls.values())-terms[k]) < 2*LIMIT for k in TERMS),
            "field or refinement difference")
    return dict(measured=actual, terms=terms, walls=walls,
                energy_defect=a["energy_defect"]-b["energy_defect"])


def analyze(cases):
    require(cases.keys() == inventory().keys(), "missing or extra torque cases")
    reflection, fields, grid = {}, {}, {}
    for n in pairs.GRIDS:
        for seed in pairs.SEEDS:
            a, b = [cases[f"{seed}-{s}-{n}"] for s in pairs.SIGNS]
            row = contrast.reflection(a, b)
            row["components"] = {k: abs(v) for k, v in difference(a, b)["terms"].items()}
            reflection[f"{seed}-{n}"] = row
        for sign in pairs.SIGNS:
            a, b = [cases[f"{seed}-{sign}-{n}"] for seed in pairs.SEEDS]
            fields[f"{sign}-{n}"] = dict(contrast.paired(a, b), **difference(a, b))
    for seed in pairs.SEEDS:
        for sign in pairs.SIGNS:
            grid[f"{seed}-{sign}"] = difference(cases[f"{seed}-{sign}-16"], cases[f"{seed}-{sign}-8"])
    return dict(cases=cases, reflection=reflection, guide_minus_zero=fields, fine_minus_coarse=grid,
                passed=all(row["passed"] for row in reflection.values()))


def review(directory, last):
    raw = (OLD/"rows/provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == PRIOR and pairs.review(OLD/"rows")["passed"], "prior histories")
    scripts = [OLD.parent/n for n in ("check_surface.py", "spin.py", "spin_grid.py", "specific.py",
                                      "field/field.py", "isolated/isolated.py", "isolated/torque/torque.py")]
    inputs = dict(solver=SOLVER, **{p.name: sha256(p.read_bytes()).hexdigest() for p in scripts})
    releases = {}
    require(last in CLOCKS, "unknown torque clock")
    for steps in CLOCKS:
        folder = directory/f"steps-{steps}"
        data = (folder/"provenance.json").read_bytes()
        meta = json.loads(data)
        require(meta["revision"] == SOURCE and meta["binaries"] == {"gas-blob": SOLVER}
                and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16
                and meta["runs"].keys() == inventory().keys(), "torque build or inventory")
        cases = {}
        for key, args in inventory().items():
            old = json.loads((OLD/"rows"/f"kinetic-{key}.txt").read_bytes())
            row = packet(meta["runs"][key], (folder/(key+".txt")).read_bytes(), inputs, (*args, steps))
            cases[key] = case(row, old, *args, steps)
        releases[str(steps)] = dict(manifest=sha256(data).hexdigest(), **analyze(cases))
        if steps == last:
            break
        require(releases[str(steps)]["passed"], "unqualified first release")
    changes = {}
    if last == 64:
        changes = {key: difference(releases["64"]["cases"][key], releases["32"]["cases"][key])
                   for key in inventory()}
    return dict(revision=SOURCE, binary=SOLVER, prior_manifest=PRIOR, clocks=releases,
                half_step_minus_full=changes, passed=all(v["passed"] for v in releases.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("last", type=int, choices=CLOCKS)
    args = parser.parse_args()
    try:
        report = review(HERE, args.last)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as exc:
        parser.exit(2, f"invalid torque comparison: {exc}\n")
    sys.exit(0 if report["passed"] else 1)
