#!/usr/bin/env python3
"""Pair rotating cores by spin, mass, momentum, gravity and resolution."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
if (BASE / "specific.py").is_file():
    sys.path.insert(0, str(BASE))
import specific
from specific import require

FIELDS = ("guide", "zero")
SIGNS = ("plus", "minus")
FORCES = ("gravity", "control")
GRIDS = (8, 16)
SCALARS = ("mass_ratio", "angular_ratio", "specific_angular_ratio",
           "inward", "outward", "polar_outward")
FILTER = re.compile("[0-9a-f]{64}")
LIMIT = 1e-10


def digest(raw):
    return sha256(raw).hexdigest()


def inventory():
    return {f"{field}-{n}-{sign}-{force}": (field, n, sign+"-"+force)
            for field in FIELDS for n in GRIDS for sign in SIGNS for force in FORCES}


def command(field, n, name):
    args = f"{name} {n} 32"
    flag, option = ("grid", "--guide ") if field == "guide" else ("zero", "")
    return ["bash", "-ec",
            f"timeout 900 ./solver --spin-{flag} {args} --surface record.faces > solver.txt && "
            f"timeout 900 python3 -B field.py {option}{args} solver.txt record.faces"]


def packet(job, body, inputs, field, n, name):
    require(job["args"] == command(field, n, name) and job["inputs"] == inputs
            and job["return_code"] == 0 and job["cpu"] == job["threads"] == 1
            and job["memory"] == "6Gi", name+" command or resources")
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "6442450944"), name+" runtime")
    count = job["trailing_lfs_removed"]
    require(type(count) is int and 0 <= count <= 4 and digest(body) == job["archived_sha256"]
            and digest(body+b"\n"*count) == job["output_sha256"], name+" output")
    return json.loads(body)


def case(row, field, n, name):
    require(row["schema"] == "blob-spin-grid-v1" and row["name"] == name
            and row["field_mode"] == field and row["side"] == n and row["steps"] == 32
            and row["dt"] == 1/256 and row["time"] == 1/8 and row["limit"] == LIMIT
            and row["passed"] is True and not row["failed"], name+" case")
    for key in ("initial_sha256", "initial_hydro_sha256", "stdout_sha256", "sha256"):
        require(FILTER.fullmatch(row[key]), name+" "+key)
    for key in ("max_initial_pressure_error", "max_initial_integral_error"):
        require(0 <= row[key] < 1e-14, name+" "+key)
    for region, count in (("core", (n//4)**3), ("offset", 12*(n//8)**3)):
        box = row["regions"][region]
        require(box["cells"] == count, name+" volume")
        for endpoint in ("initial", "final"):
            state = box[endpoint]
            require(state["mass"] > 0, name+" mass")
            if field == "zero":
                require(state["magnetic_energy"] == state["peak_field"] == 0., name+" zero field")
    core, metrics = row["regions"]["core"], row["core"]
    require(core["boundary_faces"] == 6*(n//4)**2 and set(metrics) == {*SCALARS, "magnetic_ratio"}
            and all(math.isfinite(metrics[k]) for k in SCALARS), name+" measurements")
    for key, ratio in zip(("mass", "lz", "specific_lz"), SCALARS):
        require(math.isclose(core["final"][key]/core["initial"][key], metrics[ratio],
                             rel_tol=1e-13), name+" "+key)
    require(metrics["polar_outward"] == core["outward"][2], name+" polar flow")
    if field == "zero":
        require(metrics["magnetic_ratio"] is None and all(row["measured"][k] == 0 for k in
                ("guide_bz", "div_cell_ls_rms", "div_face_mean_rms", "div_face_limited_rms",
                 "relative_field_rms", "relative_mean_drift")), name+" spurious field")
    else:
        require(row["measured"]["guide_bz"] == 1/8 and
                math.isclose(core["final"]["magnetic_energy"]/core["initial"]["magnetic_energy"],
                             metrics["magnetic_ratio"], rel_tol=1e-13), name+" guide")
    return dict(budget=specific.decompose(core), metrics=metrics, hydro=row["initial_hydro_sha256"],
                initial=row["initial_sha256"], faces=row["sha256"], stdout=row["stdout_sha256"])


def paired(guide, zero):
    require(guide["hydro"] == zero["hydro"] and guide["initial"] != zero["initial"],
            "mixed initial states")
    require(guide["budget"]["j0"] == zero["budget"]["j0"], "initial specific angular momentum")
    changes = {key: guide["metrics"][key]-zero["metrics"][key] for key in SCALARS}
    return dict(budget=specific.difference(guide["budget"], zero["budget"]), metrics=changes)


def reflection(plus, minus):
    keys = list(SCALARS)
    if plus["metrics"]["magnetic_ratio"] is not None:
        keys.append("magnetic_ratio")
    require(plus["budget"]["j0"] > 0 > minus["budget"]["j0"], "wrong initial signs")
    errors = {k: abs(plus["metrics"][k]-minus["metrics"][k]) for k in keys}
    residuals = specific.difference(plus["budget"], minus["budget"])
    errors.update({k: abs(v) for k, v in residuals["terms"].items()})
    return dict(errors=errors, passed=max(errors.values()) < LIMIT)


def analyze(cases):
    require(cases.keys() == inventory().keys(), "field inventory")
    symmetry, changes, interactions, directions = {}, {}, {}, {}
    for n in GRIDS:
        for field in FIELDS:
            for force in FORCES:
                symmetry[f"{field}-{n}-{force}"] = reflection(
                    *(cases[f"{field}-{n}-{s}-{force}"] for s in SIGNS))
            for sign in SIGNS:
                a, b = [cases[f"{field}-{n}-{sign}-{f}"] for f in FORCES]
                require(a["initial"] == b["initial"] and a["hydro"] == b["hydro"], "gravity seed")
        for sign in SIGNS:
            for force in FORCES:
                suffix = f"{n}-{sign}-{force}"
                changes[suffix] = paired(*(cases[f"{f}-{suffix}"] for f in FIELDS))
            a, b = [changes[f"{n}-{sign}-{f}"] for f in FORCES]
            interactions[f"{n}-{sign}"] = dict(
                budget=specific.difference(a["budget"], b["budget"]),
                metrics={k: a["metrics"][k]-b["metrics"][k] for k in SCALARS})
    for sign in SIGNS:
        for force in FORCES:
            values = [changes[f"{n}-{sign}-{force}"]["budget"]["measured"] for n in GRIDS]
            directions[f"{sign}-{force}"] = [(v > 0)-(v < 0) for v in values]
    return dict(cases=cases, guide_minus_zero=changes, gravity_minus_control=interactions,
                direction=directions, reflection=symmetry,
                passed=all(v["passed"] for v in symmetry.values()))


def review(directory):
    prior = specific.review(BASE/"grid")
    require(prior == json.loads((BASE/"grid/specific.json").read_bytes()), "prior decomposition")
    data = json.loads((directory/"provenance.json").read_bytes())
    binary = data["binaries"]["gas-blob"]
    require(FILTER.fullmatch(binary) and data["profile"] == "release" and data["lto"] == "off"
            and data["codegen_units"] == 16, "build")
    scripts = [BASE/name for name in ("check_surface.py", "spin.py", "spin_grid.py")]+[HERE/"field.py"]
    inputs = dict(solver=binary, **{p.name: digest(p.read_bytes()) for p in scripts})
    jobs = data["runs"]
    require({k for k, v in jobs.items() if v["args"][0] == "bash"} == set(inventory()), "job inventory")
    cases = {}
    for key, (field, n, name) in inventory().items():
        row = packet(jobs[key], (directory/(key+".txt")).read_bytes(), inputs, field, n, name)
        if field == "guide":
            old = json.loads((BASE/f"grid/{n}-32-{name}.txt").read_bytes())
            require(all(row[k] == value for k, value in old.items()), key+" changed guide records")
        cases[key] = case(row, field, n, name)
    return dict(binary=binary, revision=data["revision"], prior_sha256=prior["source_sha256"],
                **analyze(cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    try:
        report = review(args.rows)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, ArithmeticError, OSError) as exc:
        parser.exit(2, f"invalid cloud pairing: {exc}\n")
    sys.exit(0 if report["passed"] else 1)
