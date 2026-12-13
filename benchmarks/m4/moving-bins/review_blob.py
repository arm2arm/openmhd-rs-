"""Verify self-gravity window traces against the moving release and controls."""
import gzip
import json
import math
from pathlib import Path
import sys
import review

HERE = Path(__file__).resolve().parent


def audit(root):
    build = review.release(root)
    meta = review.read(review.build_dir(root)/"state/outputs/outputs/build.json")
    blob = meta["blob"]
    packed = review.build_dir(root)/"state/outputs/outputs/blob.gz"
    review.require(review.digest(packed) == blob["compressed"]
                   and review.sha(gzip.decompress(packed.read_bytes())) == blob["binary_sha256"],
                   "blob release")
    build.update(binary_sha256=blob["binary_sha256"], script=review.digest(HERE/"run_blob.py"))
    cases = {}
    checks = {}
    for mode in ("control", "equal", "mixed", "restart"):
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
        cases[mode] = dict(workflow=uid, trace=r["trace"], checkpoint=checkpoint, **d)
    m, c = cases["mixed"], cases["control"]
    checks["byte_restart"] = (m["trace"] == cases["restart"]["trace"]
                              and m["checkpoint"] == cases["restart"]["checkpoint"])
    checks["gravity"] = m["inward"]-c["inward"] > 1e-4 and m["spread"]-c["spread"] > 1e-6
    checks["clock_agreement"] = all(abs(m[k]-cases["equal"][k]) <= 0.005
                                    for k in ("core_mass", "inward", "spread"))
    return dict(**build, passed=all(checks.values()), checks=checks, cases=cases)


if __name__ == "__main__":
    result = audit(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(result["checks"])
    if not result["passed"]:
        raise SystemExit(1)
