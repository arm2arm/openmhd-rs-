#!/usr/bin/env python3
"""Check the two projected-kick releases against the matched kinetic controls."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import audit
from audit import HERE, LIMIT, iso, require

sys.path.insert(0, str(HERE.parent/"torque"))
import verify
from compare import contrast, inventory, pairs, specific


SOURCE = "d2adaec331bb311b12f94026e84f53d61ecfbe6b"
SOLVER = "56e4876b78a6106e0d246eceee260b829e2172ca3f504e9062a5a8c804a4cb53"
PYTHON = "e4c9bad3d86958299e8dcd37a4415d6d194566b134e5d06a3a846271abbea563"
RUST = "eeed6a46e8f23b75b1728f456a530137ce9862c118470677942accf23b5ee917"
RELEASES = {
    32: ("cp28a", "05eecc000531ca792b521101cfa2fa3b39aca567713dd11eea3b2b9fc703c82b"),
    64: ("cp28b", "fe2ac540f7825793b817766e5f6a8abb721129cb259e457d871e0d685889a8a5"),
}


def command(seed, spin, n, steps):
    args = f"{seed} {spin} {n} {steps}"
    return ["bash", "-ec",
            f"timeout 1800 ./solver --projected {args} --surface record.faces --work work.txt > solver.txt && "
            f"timeout 1800 python3 -B audit.py {args} solver.txt record.faces work.txt"]


def case(row, prior, seed, spin, n, steps):
    require(pairs.finite(row) and row["schema"] == "blob-projected-v1"
            and row["name"] == f"projected-{seed}-{spin}" and row["field_mode"] == seed
            and row["side"] == n and row["steps"] == steps and row["dt"] == 1/(8*steps)
            and row["time"] == 1/8 and row["limit"] == LIMIT and row["passed"] is True
            and row["failed"] == [] and row["max_initial_pressure_error"] < iso.field.SEED_LIMIT
            and row["max_initial_integral_error"] < iso.field.SEED_LIMIT, "case or initial data")
    require(all(contrast.FILTER.fullmatch(row[k]) for k in ("sha256", "work_sha256", "stdout_sha256",
                                                            "initial_sha256", "initial_hydro_sha256")),
            "native digests")
    if prior is None:
        require(n == 32 and steps == 64, "missing kinetic partner")
    else:
        require(row["initial_sha256"] == prior["initial"]
                and row["initial_hydro_sha256"] == prior["hydro"], "different kinetic seed")
    energy, thermal, direct = row["energy"], row["thermal"], row["gravity"]
    require(not iso.energy_failures("face", energy) and row["max_cell_step_residual"] < LIMIT
            and all(v < LIMIT for k, v in direct.items() if k.startswith("max_"))
            and direct["exact_pairs"] == n**3*(n**3-1)//2 and direct["epsilon"] == iso.EPS
            and row["parity"]["max_mean_drift"] < LIMIT
            and abs(energy["final_total"]-energy["initial_total"]-energy["last_defect"]) < LIMIT,
            "energy, force or cell checks")
    history = row["projection"]
    require(len(history) == steps and len(row["density_ratio"]) == steps+1
            and all(1 <= v <= n**3 for v in row["density_ratio"]), "frame inventory")
    for step in history:
        a, b, target, scale = (step[k] for k in ("a", "b", "target", "scale"))
        require(0 < scale <= 2 and abs(audit.root(a, b, target)-scale) < LIMIT
                and abs((a*scale+b)*scale-target) < LIMIT and 0 <= step["scale_error"] < LIMIT
                and 0 <= step["work_error"] < LIMIT and step["impulse"] > 0
                and 0 <= step["correction"] <= step["impulse"], "projected step")
    change = math.fsum(s["correction"] for s in history)/math.fsum(s["impulse"] for s in history)
    require(change == row["impulse_distortion"] and
            abs(energy["work"]-energy["face_work"]) < LIMIT and
            abs(energy["kinetic_work"]-energy["work"]) < LIMIT, "impulse or work accounting")
    heat, failed = audit.verdict(history, thermal["entropy"])
    require(not failed and all(thermal[k] == v for k, v in heat.items())
            and min(thermal["min_pressure"], thermal["min_density"], row["measured"]["min_pressure"],
                    row["measured"]["min_density"]) > 0, "positivity or entropy")
    core = row["regions"]["core"]
    metrics = row["core"]
    for k, ratio in zip(("mass", "lz", "specific_lz"), contrast.SCALARS):
        require(math.isclose(core["final"][k]/core["initial"][k], metrics[ratio], rel_tol=1e-13),
                "endpoint "+k)
    require(core["cells"] == (n//4)**3 and core["boundary_faces"] == 6*(n//4)**2
            and metrics["polar_outward"] == core["outward"][2]
            and all(v < LIMIT for region in row["regions"].values()
                    for k in ("max_step_residual", "cumulative_residual") for v in region[k].values()),
            "core or volume budgets")
    if seed == "guide":
        require(math.isclose(core["final"]["magnetic_energy"]/core["initial"]["magnetic_energy"],
                             metrics["magnetic_ratio"], rel_tol=1e-13), "core field")
    else:
        require(metrics["magnetic_ratio"] is None and core["final"]["magnetic_energy"] == 0.
                and all(row["measured"][k] == 0 for k in iso.field.DIV), "zero field")
    scales = [s["scale"] for s in history]
    return dict(budget=specific.decompose(core), metrics=metrics, initial=row["initial_sha256"],
                hydro=row["initial_hydro_sha256"],
                scale_range=[min(scales), max(scales)], impulse_distortion=change, **heat,
                initial_contrast=row["density_ratio"][0], peak_contrast=max(row["density_ratio"]),
                final_contrast=row["density_ratio"][-1], min_pressure=row["measured"]["min_pressure"],
                max_abs_defect=energy["max_abs_defect"], max_abs_step_defect=energy["max_abs_step_defect"],
                divergence={k: row["measured"][k] for k in iso.field.DIV},
                minus_kinetic=None if prior is None else
                {k: metrics[k]-prior["metrics"][k] for k in contrast.SCALARS})


def histories(folder, steps, prior, inputs, build, *, group, digest, cases_to_run, command_line, cpu, memory):
    raw = (folder/"provenance.json").read_bytes()
    meta = json.loads(raw)
    require(sha256(raw).hexdigest() == digest and meta["revision"] == build["revision"]
            and meta["binaries"] == {"gas-blob": inputs["solver"]} and meta["profile"] == "release"
            and meta["lto"] == "off" and meta["codegen_units"] == 16
            and all(meta[k] == build[k] for k in ("build_job", "source_tgz_sha256", "rustc"))
            and meta["runs"].keys() == cases_to_run.keys(), "build or inventory")
    cases = {}
    for key, args in cases_to_run.items():
        job = meta["runs"][key]
        raw = (folder/(key+".txt")).read_bytes()
        require(job["group"] == group and job["name"] == f"om26-{group}-{key}.1"
                and job["args"] == command_line(*args, steps) and job["inputs"] == inputs
                and job["return_code"] == 0 and job["cpu"] == job["threads"] == cpu
                and job["resources"][:2] == ["x86_64", "1"]
                and job["memory"] == f"{memory}Gi" and int(job["resources"][-1]) == memory*2**30
                and sha256(raw).hexdigest() == job["archived_sha256"]
                and sha256(raw+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"],
                "history receipt "+key)
        cases[key] = case(json.loads(raw), prior[key] if prior is not None else None, *args, steps)
    reflection, fields = {}, {}
    for n in sorted({args[2] for args in cases_to_run.values()}):
        for seed in pairs.SEEDS:
            result = contrast.reflection(*(cases[f"{seed}-{sign}-{n}"] for sign in pairs.SIGNS))
            require(result["passed"], "spin reflection")
            reflection[f"{seed}-{n}"] = result
        for sign in pairs.SIGNS:
            fields[f"{sign}-{n}"] = contrast.paired(*(cases[f"{seed}-{sign}-{n}"] for seed in pairs.SEEDS))
    return dict(manifest=digest, cases=cases, reflection=reflection, guide_minus_zero=fields)


def reader_inputs():
    base = HERE.parent.parent
    files = [base/f for f in ("spin.py", "spin_grid.py", "check_surface.py", "field/field.py",
                              "isolated/isolated.py", "isolated/projected/audit.py")]
    return {f.name: sha256(f.read_bytes()).hexdigest() for f in files}


def review(last):
    kinetic = verify.review()["clocks"]
    scripts = reader_inputs()
    tests = dict(scripts, **{"test_audit.py": sha256((HERE/"test_audit.py").read_bytes()).hexdigest()})
    verify.control_packet(HERE/"controls", PYTHON, {"cp28p": 6}, tests)
    build = verify.control_packet(HERE/"rust-controls", RUST, {"cp28r": 24})
    require(build["revision"] == SOURCE, "different control build")
    result = {}
    for steps, (group, digest) in RELEASES.items():
        result[str(steps)] = histories(HERE/f"steps-{steps}", steps, kinetic[str(steps)]["cases"],
                                       dict(scripts, solver=SOLVER), build, group=group, digest=digest,
                                       cases_to_run=inventory(), command_line=command, cpu=1, memory=6)
        if steps == last:
            break
    return dict(source=SOURCE, binary=SOLVER, rust=RUST, python=PYTHON, clocks=result, passed=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("last", type=int, choices=RELEASES)
    try:
        print(json.dumps(review(cli.parse_args().last), indent=2, sort_keys=True, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        cli.exit(2, f"invalid projected comparison: {error}\n")
