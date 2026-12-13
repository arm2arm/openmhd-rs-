"""Verify self-gravity window traces against the moving release and controls."""
import gzip
import json
import math
from pathlib import Path
import sys
import zipfile
import review

HERE = Path(__file__).resolve().parent


def export(root, dest):
    build = review.release(root)
    meta = review.read(review.build_dir(root)/"state/outputs/outputs/build.json")
    blob = meta["blob"]
    packed = review.build_dir(root)/"state/outputs/outputs/blob.gz"
    review.require(review.digest(packed) == blob["compressed"]
                   and review.sha(gzip.decompress(packed.read_bytes())) == blob["binary_sha256"],
                   "blob release")
    build.update(binary_sha256=blob["binary_sha256"], script=review.digest(HERE/"run_blob.py"))
    samples = {}
    for mode in MODES:
        folder = root/("blob-"+mode)
        out, uid = review.outputs(folder)
        r = review.read(out/"run.json")
        job = dict(**build, mode=mode, threads=1)
        review.require(r["case"] == job == review.read(folder/"stage/case.json")
                       and r["status"] == 0 and not r["stderr"]
                       and r["args"] == ["moving-"+mode]
                       and review.digest(folder/"stage/case.py") == job["script"]
                       and review.digest(folder/"stage/blob.gz") == blob["compressed"]
                       and review.sha(gzip.decompress((folder/"stage/runtime.gz").read_bytes()))
                       == job["math_sha256"], "case identity")
        raw = gzip.decompress((out/"trace.gz").read_bytes())
        review.require(review.sha(raw) == r["trace"] and review.digest(out/"trace.gz") == r["compressed"],
                       "blob output")
        samples[mode] = (raw, uid)
    result = evaluate(build, samples)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest.with_suffix(".zip"), "w") as data:
        for mode, (raw, _) in samples.items():
            data.writestr(zipfile.ZipInfo(mode+".txt"), raw)
    dest.write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")


MODES = ("control", "equal", "mixed", "restart")


def evaluate(build, samples):
    cases = {}
    checks = {}
    for mode in MODES:
        raw, uid = samples[mode]
        lines = raw.decode().splitlines()
        d = dict(v.split() for v in lines)
        checkpoint = d.pop("checkpoint")
        review.require(len(checkpoint) == 64 and len(lines) == len(d)+1 and len(d) == 17, "schema")
        d = {k:float(v) for k,v in d.items()}
        checks[mode] = (all(math.isfinite(x) for x in d.values()) and d["time"] == 1/128
                        and d["calls"] == 8 and d["mixed"] == (0 if mode == "equal" else 4)
                        and d["pressure"] > 0 and d["density"] > 0 and d["work_error"] <= 1e-12
                        and d["budget"] <= 1e-10 and d["mean"] <= 1e-9 and d["solve"] <= 1e-9
                        and d["gcl"] <= 1e-12)
        cases[mode] = dict(workflow=uid, trace=review.sha(raw), checkpoint=checkpoint, **d)
    m, c = cases["mixed"], cases["control"]
    checks["byte_restart"] = (m["trace"] == cases["restart"]["trace"]
                              and m["checkpoint"] == cases["restart"]["checkpoint"])
    checks["gravity"] = m["inward"]-c["inward"] > 1e-4 and m["spread"]-c["spread"] > 1e-6
    checks["clock_agreement"] = all(abs(m[k]-cases["equal"][k]) <= 0.005
                                    for k in ("core_mass", "inward", "spread"))
    return dict(**build, passed=all(checks.values()), checks=checks, cases=cases)


def replay(dest):
    old = review.read(dest)
    pin = {k:old[k] for k in ("parent", "source", "binary_sha256", "math_sha256", "script")}
    with zipfile.ZipFile(dest.with_suffix(".zip")) as data:
        review.require(sorted(data.namelist()) == sorted(k+".txt" for k in MODES), "all gas traces")
        samples = {k:(data.read(k+".txt"), old["cases"][k]["workflow"]) for k in MODES}
    result = evaluate(pin, samples)
    review.require(result == old, "gravity verdict changed")
    print(result["checks"])
    if not result["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: review_blob.py [REANA_RESULTS_TO_EXPORT] EVIDENCE_JSON")
    dest = Path(sys.argv[-1])
    if len(sys.argv) == 3:
        export(Path(sys.argv[1]), dest)
    replay(dest)
