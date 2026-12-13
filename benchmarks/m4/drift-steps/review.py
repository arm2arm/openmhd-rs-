"""Reconcile C03 global controls and individual-timestep REANA receipts."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

from compare import measure, compare, require

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "benchmarks/m2/c03/recovery"))
from reduce import build_info, digest, outputs, read


def review(folder, baseline, phase):
    short = phase == "short"
    windows = {"cfl": 64, "cfl-16": 16, "cfl-8": 8, "cfl-4": 4}
    cfl = phase in windows
    require(phase in ("short", "refine") or cfl, "phase")
    denominator = windows.get(phase, 64)
    end = 1 / denominator
    reference_count = 65536 // denominator
    prefix = "time" if denominator == 64 else phase
    build = build_info(folder / "compatible")
    if short:
        old = build_info(baseline / "compatible")
        marker = read(ROOT / "tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json")
        require(marker["passed"] and marker["build"]["source"] == old["source"]
                and old["source"].startswith("bdeda42e1f"), "one completed Drift baseline")
    else:
        pre = read(folder / "short.json")
        require(pre["passed"] and pre["source"] == build["source"] and pre["build"] == build,
                "same release passed the short checks")
    if cfl:
        refinement=read(folder/"refine.json")
        require(refinement["passed"] and refinement["build"]==build, "verified refinement")
        if denominator != 64:
            previous = {16: "cfl", 8: "cfl-16", 4: "cfl-8"}[denominator]
            gate = read(folder / f"{previous}.json")
            require(gate["phase"] == previous and gate["build"] == build and gate["passed"],
                    "earlier CFL comparison")
    cases, groups = {}, {}
    for problem in (("vortex", "blast") if short else ("vortex",)):
        for motion in ("fixed", "rigid-rest"):
            name = f"{problem}-{motion}"
            levels = ([("global",4),("equal",4),("restart",4)] if short else
                      [("global",32),("equal",32),("ref",1024),("mixed",32),("mixed",64),("mixed",128)])
            if cfl:
                levels = [("ref",reference_count),("cfl",128 // denominator)]
            group = {}
            if short:
                control = baseline / ("preserve-" + name)
                out, _ = outputs(control)
                spec = read(control / "stage/control.json")
                expected = gzip.decompress((out / "direct.gz").read_bytes())
                require(spec["source"] == old["source"] and spec["binary_sha256"] == old["binary_sha256"]
                        and spec["parent"] == old["parent"] and spec["flag"] == "--cartesian-drift-hlld-v1",
                        "Drift control provenance")
            for mode,count in levels:
                key = f"{prefix}-{name}-{mode}-{count}"
                path = folder / key
                out, workflow = outputs(path)
                job = read(path / "stage/case.json")
                report = read(out / "run.json")
                require(job == report["case"] and all(job[k] == v for k,v in build.items())
                        and job["mode"] == mode and job["motion"] == motion and job["count"] == count
                        and job["n"] == (8 if short else 16) and job["threads"] == (2 if short else 4)
                        and job["fixture"] == ("periodic-orszag-tang-v1" if problem == "vortex" else "periodic-blast-v1")
                        and job["end"] == (spec["end"] if short else end), "physical case or parent")
                require(digest(path / "stage/case.py") == digest(HERE / "run_case.py")
                        and digest(out / "trace.gz") == report["compressed"], "runner and packed output")
                for packed, field in (("vortex.gz","binary_sha256"),("runtime.gz","math_sha256")):
                    require(hashlib.sha256(gzip.decompress((path/"stage"/packed).read_bytes())).hexdigest()
                            == job[field], "native executable and library")
                raw = gzip.decompress((out / "trace.gz").read_bytes())
                trace = hashlib.sha256(raw).hexdigest()
                commands = report["commands"]
                require(report["trace"] == commands[0]["stdout"] == trace, "scientific trace")
                if mode == "restart":
                    require(len(commands)==5 and [x["status"]==0 for x in commands]==[True,True,False,False,True]
                            and report["pending"] > 0 and len(report["checkpoint"])==64,
                            "restart validation and rejected configurations")
                else:
                    require(len(commands)==1 and commands[0]["status"]==0, "native command")
                if short and mode=="global":
                    require(raw==expected, "switch-off trace changed")
                label = mode+str(count) if mode=="mixed" else mode
                group[label] = measure(job, raw)
                cases[key] = dict(workflow=workflow, inputs=digest(path/"state/inputs.json"),
                                  result=digest(path/"state/result.json"), report=report,
                                  diagnostics=group[label][0])
            if short:
                same = group["equal"][0]["endpoint"] == group["global"][0]["endpoint"]
                groups[name] = dict(one_bin=same, passed=same)
            elif cfl:
                ref, fields = group["ref"]
                rep, values = group["cfl"]
                if denominator == 64:
                    previous = refinement["cases"][f"time-{name}-ref-1024"]
                    require(previous==cases[f"time-{name}-ref-1024"], "same reference workflow")
                errors = {k:float(np.linalg.norm(values[k]-a,axis=1).sum()/np.linalg.norm(a,axis=1).sum())
                          for k,a in fields.items()}
                checks = dict(mixed=rep["mixed_intervals"]>=2 and rep["pending_peak"]>0,
                              divergence=rep["divergence"]["face_limited"]<=.1,
                              accuracy=max(errors.values())<.005,
                              budget=all(abs(a-b)/s<=1e-10 for a,b,s in
                                         zip(rep["totals"],ref["totals"],ref["scales"])))
                if denominator != 64:
                    checks["reference_divergence"] = ref["divergence"]["face_limited"] <= .1
                groups[name] = dict(errors=errors,checks=checks,passed=all(checks.values()))
            else:
                groups[name] = compare(group)
    require(len(cases)==len({r["workflow"] for r in cases.values()})==(4 if cfl else 12), "one job per case")
    return dict(phase=phase, source=build["source"], build=build, cases=cases, groups=groups,
                passed=all(v["passed"] for v in groups.values()))


if __name__=="__main__":
    result = review(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
    print(json.dumps(result, indent=2, allow_nan=False))
    sys.exit(0 if result["passed"] else 1)
