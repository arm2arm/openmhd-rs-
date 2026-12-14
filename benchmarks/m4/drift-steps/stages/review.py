"""Score one set of measured clock histories against the original Drift references."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
import math
from pathlib import Path

import numpy as np

from run import CASES, FRAMES, SOURCE, jobs, require, sha
from audit import audit, measure, receipt, values
from selection import MIN_LIMIT, eligible

HERE = Path(__file__).resolve().parent
ORIGINAL = HERE.parents[3]/"tests/reference/m4_drift/0de1662a25"


def original(root, phase, frame):
    key, label = (("time", "refine") if phase == "order" else ("cfl-8", "cfl-8"))
    count = 1024 if phase == "order" else 8192
    name = f"{key}-vortex-{frame}-ref-{count}"
    report = json.loads((ORIGINAL/(label+".json")).read_bytes())
    value = report["cases"][name]
    record = value["report"]
    data = (root/(name+".gz")).read_bytes()
    raw = gzip.decompress(data)
    require(report["passed"] and report["source"][:10] == ORIGINAL.name and
            sha(data) == record["compressed"] and sha(raw) == record["trace"], "reference hashes")
    diag, state = measure(record["case"],raw)
    if phase == "cost":
        limits = [values(row.split()[9:10])[0] for row in raw.splitlines() if row.startswith(b"STAGE ")]
        require(len(limits) == 2*count and min(limits) == MIN_LIMIT[frame], "CFL screen")
    require(diag["endpoint"] == value["diagnostics"]["endpoint"]
            and diag["divergence"]["face_limited"]<=0.1, "reference endpoint")
    return diag,state


def one(args):
    folder, label, job = args
    row = json.loads((folder/label/"receipt.json").read_bytes())
    case = row["case"]
    require(case["key"] == label and case["phase"] == label.split("-")[0]
            and case["source"] == SOURCE and case["runner"] == sha((HERE/"run.py").read_bytes()),
            "runner or source")
    data = (folder/label/"trace.gz").read_bytes()
    require(sha(data) == row["compressed"], "compressed trace")
    raw = gzip.decompress(data)
    receipt(job,row,raw)
    diag, state = audit(job,raw)
    diag.update(binary=case["binary"], seconds=row["calls"][0]["solver"], trace=row["trace"])
    return label, diag, state


def score(folder, phase, workers):
    cases = eligible(jobs(phase))
    with ProcessPoolExecutor(workers) as pool:
        results = list(pool.map(one, [(folder,label,job) for label,job in cases.items()]))
    require(len({d["binary"] for _,d,_ in results}) == 1, "one binary per campaign")
    groups = {}
    for frame in FRAMES:
        modes = {cases[k]["mode"]+str(cases[k]["count"]):(d,state) for k,d,state in results
                 if cases[k]["frame"] == frame}
        details = {key:d for key,(d,_) in modes.items()}
        group = groups[frame] = dict(cases=details)
        checks = {}
        if phase != "cost":
            n = 4 if phase == "short" else 32
            checks["one_bin"] = details[f"global{n}"]["endpoint"] == details[f"equal{n}"]["endpoint"]
        if phase == "short":
            ref = details["global4"]
        else:
            ref, target = original(folder,phase,frame)
            group["reference"] = ref["endpoint"]
            for d,fields in modes.values():
                d["errors"] = {k:float(np.linalg.norm(fields[k]-v,axis=1).sum() /
                                       np.linalg.norm(v,axis=1).sum()) for k,v in target.items()}
            checks["accuracy"] = all(max(d["errors"].values()) < .005 for d in details.values())
        checks["budgets"] = all(abs(x-y)/s<=1e-10 for d in details.values() for x,y,s in
                                zip(d["totals"],ref["totals"],ref["scales"]))
        checks["divergence"] = all(d["divergence"]["face_limited"]<=.1 for d in details.values())
        if phase == "order":
            errors = [details[f"split{n}"]["errors"]["magnetic"] for n in (32,64,128)]
            order = [math.log2(x/y) for x,y in zip(errors,errors[1:])]
            group["magnetic_orders"] = order
            checks["order"] = min(order) >= 1.8
        if phase == "cost":
            group["reference_min_cfl"] = MIN_LIMIT[frame]
            group["excluded_cap_counts"] = sorted(job["count"] for k,job in jobs(phase).items()
                                                   if job["frame"] == frame and k not in cases)
            for key in ("mid16","auto16","wide16"):
                candidate = details[key]
                matched = [d for name,d in details.items() if name.startswith("global")
                           and all(d["errors"][k] <= x for k,x in candidate["errors"].items())]
                best = min(matched,key=lambda d:d["riemann_calls"],default=None)
                candidate["matched_steps"] = best["events"] if best else None
                candidate["saves_work"] = bool(best and candidate["riemann_calls"] < best["riemann_calls"]
                                                and candidate["projections"] <= best["projections"])
        group.update(checks=checks, passed=all(checks.values()))
    return dict(phase=phase, source=SOURCE, groups=groups,
                passed=all(g["passed"] for g in groups.values()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path)
    cli.add_argument("phase",choices=list(CASES))
    cli.add_argument("--workers",type=int,default=1,choices=range(1,21))
    args = cli.parse_args()
    print(json.dumps(score(args.folder,args.phase,args.workers),allow_nan=False,indent=2))
