#!/usr/bin/env python3
"""Compare synchronized blast clocks with both matched linear HLLE CT references."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import zlib

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
if (BASE/"live_blast.py").is_file():
    sys.path.insert(0, str(BASE))
import live_blast as b

require = b.require
SOURCE = "d649fd53776e7ca911b3ccbede94448c3c1efc31"
MANIFEST = "e08cad4da3594507b8a11b114be39c8b26bb90b50949fe38f68a2e8d01687abd"
ORIGINAL = "32ad86b92c9a6d0691da6752e345538428c2a8f447e99d60e0f96f07f5d4da12"


def command(mode):
    require(mode in b.MOTIONS, "half-step motion")
    return ["timeout", "7200", "./solver", "live-blast", mode, "16", "4", "half"]


def receipt(job, mode, binary):
    require(job["args"] == command(mode) and job["inputs"] == {"solver": binary}
            and job["group"] == "hbl27r" and job["name"] == f"om26-hbl27r-{mode}-16.1"
            and job["cpu"] == job["threads"] == 4 and job["memory"] == "8Gi"
            and job["return_code"] == 0 and type(job["return_code"]) is int
            and all(b.SHA.fullmatch(job[k]) for k in ("command_sha256", "image_sha256")),
            "half-step receipt")
    arch, cores, _, memory = job["resources"]
    require(arch == "x86_64" and int(cores) > 0 and memory == "8589934592", "observed resources")


def prior():
    source = (BASE/"rows/provenance.json").read_bytes()
    saved = (BASE/"through-16.json").read_bytes()
    require(sha256(source).hexdigest() == MANIFEST and sha256(saved).hexdigest() == ORIGINAL,
            "original blast provenance")
    grids = {}
    report = b.review(BASE/"rows", "16", capture=grids)
    require(report["passed"] and json.loads(json.dumps(report, allow_nan=False)) == json.loads(saved)
            and set(grids) == {f"{m}-{n}" for n in b.GROUP for m in b.MOTIONS}, "prior release")
    return report, grids


def contrast(new, old):
    """Signed changes, using the same volume measure in the two native snapshots."""
    def delta(mapping):
        return {k: new["final"][mapping][k]-old["final"][mapping][k] for k in b.DIVERGENCE}
    require(new["initial"]["sha256"] == old["initial"]["sha256"], "changed native initial snapshot")
    fields = ("gas_energy", "magnetic_energy", "Etot", "press")
    def integrals(row):
        return row["comparison"]["remapped"]["integrals"]
    return dict(raw=delta("divergence_rms"), dimensionless=delta("dimensionless_divergence_rms"),
                peak_deformation=new["peak_deformation"]-old["peak_deformation"],
                native_magnetic=new["final"]["magnetic_energy"]-old["final"]["magnetic_energy"],
                remapped={k: integrals(new)[k]-integrals(old)[k] for k in fields})


def sensitivity(report, grids, n):
    import references as ct
    refs, identity = ct.references(n)
    data = {m: grids[f"{m}-{n}"] for m in b.MOTIONS}
    result = ct.compare(data, refs)
    for mode in b.MOTIONS:
        observed = report["cases"][f"{mode}-{n}"]["comparison"]["field_l1"]
        require(result["cases"][ct.ORIGINAL][mode] == observed, "changed CT comparison")
    return dict(identity=identity, **result), refs[ct.ORIGINAL]


def review(directory=None):
    original, grids = prior()
    from review_c03_fields import difference

    old, failed = {}, []
    for n in b.GROUP:
        old[str(n)], ct_final = sensitivity(original, grids, n)
        if not old[str(n)]["passed"]:
            failed.append(f"original CT bounds {n}")
    result = dict(original_sha256=ORIGINAL, prior_manifest=MANIFEST, original=old,
                  failed=failed, passed=not failed)
    if directory is None:
        return result

    data = (directory/"provenance.json").read_bytes()
    meta = json.loads(data, object_pairs_hook=b.unique)
    jobs = meta["runs"]
    binary = meta["binaries"]["m2c-c03-initial"]
    require(b.SHA.fullmatch(binary) and meta["revision"] == SOURCE and meta["profile"] == "release"
            and meta["lto"] == "off" and meta["codegen_units"] == 16 and not meta.get("features")
            and set(meta["binaries"]) == {"m2c-c03-initial"}, "half-step build")
    require(jobs.keys() == {f"{m}-16" for m in b.MOTIONS}
            == {p.name[:-7] for p in directory.glob("*.txt.gz")}, "half-step inventory")
    initial, _ = b.reference(16, False)
    cases, profiles, refined, changes = {}, {}, {}, {}
    for mode in b.MOTIONS:
        key = f"{mode}-16"
        job, baseline = jobs[key], original["cases"][key]
        receipt(job, mode, binary)
        with b.packet((directory/(key+".txt.gz")).read_bytes(), job) as stream:
            case, profile = b.read_case(stream, mode, 16, initial, ct_final,
                                        baseline["initial"]["sha256"], half=True)
        profiles[mode], refined[key] = profile, profile[2]
        cases[key] = dict(case, workflow=job["name"], output_sha256=job["output_sha256"])
        if case["failed"]:
            failed.append(key)
        changes[mode] = dict(**contrast(case, baseline), l1=difference(refined[key], grids[key]))
    boost = b.compare_boost(profiles["planes"], profiles["boost"], 16, half=True)
    ct, _ = sensitivity(dict(cases=cases), refined, 16)
    if not boost["passed"]:
        failed.append("joint boost")
    if not ct["passed"]:
        failed.append("half-step CT bounds")
    signs = {name: dict(original=old["16"]["cases"][name]["magnetic_sign"],
                        half=row["magnetic_sign"]) for name, row in ct["cases"].items()}
    motion = {str(steps): contrast(rows["planes-16"], rows["fixed-16"])
              for steps, rows in ((256, original["cases"]), (512, cases))}
    result.update(revision=SOURCE, binary=binary, manifest_sha256=sha256(data).hexdigest(),
                  cases=cases, half=ct, boost=boost, signs=signs, half_minus_original=changes,
                  planes_minus_fixed=motion, passed=not failed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path, nargs="?")
    args = parser.parse_args()
    try:
        report = review(args.rows)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError, EOFError, zlib.error) as exc:
        parser.exit(2, f"invalid blast clock evidence: {exc}\n")
    sys.exit(0 if report["passed"] else 1)
