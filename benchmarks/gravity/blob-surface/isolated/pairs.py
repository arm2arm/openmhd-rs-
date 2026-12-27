#!/usr/bin/env python3
"""Reconcile both gravity work rules, both vertical fields and both senses of rotation."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
if (BASE/"specific.py").exists():
    sys.path[:0] = [str(BASE), str(BASE/"field")]
import contrast
import specific
from specific import require


RULES = ("face", "kinetic")
GRIDS = (8, 16)
SEEDS = ("guide", "zero")
SIGNS = ("plus", "minus")


def inventory():
    return {f"{rule}-{seed}-{sign}-{n}": (rule, seed, sign, n)
            for rule in RULES for seed in SEEDS for sign in SIGNS for n in GRIDS}


def command(rule, seed, sign, n):
    args = f"{rule} {seed} {sign} {n}"
    return ["bash", "-ec",
            f"timeout 900 ./solver --isolated {args} --surface record.faces --work work.txt > solver.txt && "
            f"timeout 900 python3 -B isolated.py {args} solver.txt record.faces work.txt"]


def finite(row):
    if isinstance(row, dict):
        return all(finite(v) for v in row.values())
    if isinstance(row, list):
        return all(finite(v) for v in row)
    return not isinstance(row, float) or math.isfinite(row)


def packet(job, raw, inputs, args):
    removed = job["trailing_lfs_removed"]
    require(job["args"] == command(*args) and job["inputs"] == inputs and job["return_code"] == 0
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "6Gi"
            and job["resources"][:2] == ["x86_64", "1"] and job["resources"][-1] == "6442450944"
            and removed in (0, 1) and sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw+b"\n"*removed).hexdigest() == job["output_sha256"], "isolated receipt")
    row = json.loads(raw)
    require(finite(row), "nonfinite isolated measurement")
    return row


def case(row, rule, seed, sign, n):
    name = f"{rule}-{seed}-{sign}"
    require(row["schema"] == "blob-isolated-v1" and row["name"] == name and row["rule"] == rule
            and row["field_mode"] == seed and row["spin"] == sign and row["side"] == n
            and row["cells"] == n**3 and row["faces_per_step"] == 3*n**3
            and row["steps"] == 32 and row["dt"] == 1/256 and row["time"] == 1/8
            and row["passed"] and not row["failed"], "isolated case "+name)
    for k in ("sha256", "work_sha256", "stdout_sha256", "initial_sha256", "initial_hydro_sha256"):
        require(re.fullmatch("[0-9a-f]{64}", row[k]), k)
    core = row["regions"]["core"]
    metric, e, torque = row["core"], row["energy"], row["maxwell"]
    require(core["cells"] == (n//4)**3 and core["boundary_faces"] == 6*(n//4)**2
            and row["regions"]["offset"]["cells"] == 12*(n//8)**3
            and min(row["thermal"]["min_pressure"], row["thermal"]["min_density"]) > 0, name+" volumes")
    for k, ratio in zip(("mass", "lz", "specific_lz"), contrast.SCALARS):
        require(math.isclose(core["final"][k]/core["initial"][k], metric[ratio], rel_tol=1e-13),
                name+" core "+k)
    require(metric["polar_outward"] == core["outward"][2], name+" polar mass")
    require(math.isclose(e["final_gas"]-e["initial_gas"]+e["final_u"]-e["initial_u"],
                         e["last_defect"], abs_tol=1e-13, rel_tol=0), name+" endpoint energy")
    if rule == "face":
        require(max(e["max_abs_step_defect"], e["max_abs_defect"]) < 1e-10, name+" face work")
    expected = (1 if sign == "minus" else -1)*53/1866240 if seed == "guide" else 0.
    require(abs(torque["analytic"]-expected) < 1e-18 and torque["initial"] == 0
            and abs(torque["slope"]-256*torque["first"]) < 1e-15, name+" torque prediction")
    if seed == "zero":
        require(metric["magnetic_ratio"] is None and torque["slope"] == 0.
                and all(core[k]["magnetic_energy"] == 0 for k in ("initial", "final")), name+" zero field")
    else:
        require(math.isclose(core["final"]["magnetic_energy"]/core["initial"]["magnetic_energy"],
                             metric["magnetic_ratio"], rel_tol=1e-13), name+" guide")
    return dict(budget=specific.decompose(core), metrics=metric, initial=row["initial_sha256"],
                hydro=row["initial_hydro_sha256"], faces=row["sha256"], work=row["work_sha256"],
                stdout=row["stdout_sha256"], **{k: row[k] for k in ("energy", "gravity", "thermal",
                                                                     "maxwell", "parity", "measured")})


def work_change(face, kinetic):
    require(all(face[k] == kinetic[k] for k in ("hydro", "initial"))
            and all(face["energy"][k] == kinetic["energy"][k] for k in ("initial_gas", "initial_u"))
            and face["budget"]["j0"] == kinetic["budget"]["j0"], "mixed work pair")
    return dict(budget=specific.difference(face["budget"], kinetic["budget"]),
                metrics={k: face["metrics"][k]-kinetic["metrics"][k] for k in contrast.SCALARS},
                abs_energy_error_change=abs(face["energy"]["last_defect"])-abs(kinetic["energy"]["last_defect"]),
                entropy_change=face["thermal"]["change"]-kinetic["thermal"]["change"])


def analyze(cases):
    require(cases.keys() == inventory().keys(), "missing or extra isolated histories")
    signed, fields, rules = {}, {}, {}
    for n in GRIDS:
        for rule in RULES:
            for seed in SEEDS:
                signed[f"{rule}-{seed}-{n}"] = contrast.reflection(
                    *(cases[f"{rule}-{seed}-{s}-{n}"] for s in SIGNS))
            for sign in SIGNS:
                fields[f"{rule}-{sign}-{n}"] = contrast.paired(
                    *(cases[f"{rule}-{s}-{sign}-{n}"] for s in SEEDS))
        for seed in SEEDS:
            for sign in SIGNS:
                rules[f"{seed}-{sign}-{n}"] = work_change(
                    *(cases[f"{r}-{seed}-{sign}-{n}"] for r in RULES))
    return dict(cases=cases, reflection=signed, guide_minus_zero=fields, face_minus_kinetic=rules,
                passed=all(r["passed"] for r in signed.values()))


def review(directory):
    prior = json.loads((BASE/"field/results.json").read_bytes())
    require(prior["passed"] and contrast.review(BASE/"field/rows") == prior, "periodic field replay")
    meta = json.loads((directory/"provenance.json").read_bytes())
    jobs = meta["runs"]
    binary = meta["binaries"]["gas-blob"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and meta["profile"] == "release"
            and meta["lto"] == "off" and meta["codegen_units"] == 16, "isolated build")
    scripts = [BASE/n for n in ("check_surface.py", "spin.py", "spin_grid.py")]
    scripts += [BASE/"field/field.py", HERE/"isolated.py"]
    inputs = dict(solver=binary, **{p.name: sha256(p.read_bytes()).hexdigest() for p in scripts})
    require({k for k, job in jobs.items() if job["args"][0] == "bash"} == set(inventory()), "job inventory")
    cases = {}
    for k, args in inventory().items():
        row = packet(jobs[k], (directory/(k+".txt")).read_bytes(), inputs, args)
        cases[k] = case(row, *args)
        _, seed, sign, n = args
        old = prior["cases"][f"{seed}-{n}-{sign}-gravity"]
        require(all(cases[k][label] == old[label] for label in ("initial", "hydro")), k+" changed old seed")
    return dict(revision=meta["revision"], binary=binary, **analyze(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    try:
        report = review(parser.parse_args().rows)
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        parser.exit(2, f"invalid isolated comparison: {exc}\n")
    sys.exit(0 if report["passed"] else 1)
