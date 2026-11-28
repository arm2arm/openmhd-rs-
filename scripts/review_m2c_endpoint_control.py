"""Reproduce the historical finite-endpoint comparison from the two original packets."""
import argparse
import json
from pathlib import Path

from review_m2c_temporal import END, HEUN, REQUIRED, distance, load_records, measure, order, require, sha


def compare(baseline, control, field, planes):
    previous = measure(baseline,field,planes)
    original, old = load_records(baseline,field,planes)
    plan, new = load_records(control,field,planes,endpoint_control=True)
    require(plan["baseline_sha256"] == sha(baseline.read_bytes())
            and plan["baseline_source"] == original["source"] and plan["source"] != original["source"],
            "original space/time reference packet and distinct control source")
    baseline_ids = {uid for _,uid in old.values()}
    require(not baseline_ids.intersection(uid for _,uid in new.values()), "distinct original workflows")
    for method, steps in (("heun", HEUN[planes][0]), ("rk4", 512)):
        key = f"{method}-{steps}"
        require(plan["cases"][key]["hashes"]["stdout.gz"] == original["cases"][key]["hashes"]["stdout.gz"]
                and old[method,steps][0] == new[method,steps][0],
                "bitwise unchanged non-control trajectory and stage diagnostics "+key)
    reference = old["rk4",2048][0]
    result = {}
    for stage in ("predictor","final"):
        rows = []
        for steps in HEUN[planes]:
            t = END/steps if stage == "predictor" else END
            selector = stage.upper(),t
            legacy = new["endpoint-v1",steps][0][selector]
            primary = old["heun",steps][0][selector]
            target = reference["REFERENCE" if stage == "predictor" else "FINAL", t]
            if stage == "predictor":
                gas, gauge = primary
                legacy_gas, legacy_gauge = legacy
                require(gauge == legacy_gauge and all(row[4:9] == legacy_gas[i][4:9]
                        and row[12] == legacy_gas[i][12] for i,row in gas.items()),
                        "identical first gas, cleaning, origin and constant-gauge update")
            rows.append(dict(steps=steps,time=t,legacy_error=distance(legacy,target,field),
                             candidate_error=distance(primary,target,field),
                             legacy_to_candidate=distance(legacy,primary,field)))
        slopes = {k:order([r["legacy_error"][k] for r in rows]) for k in REQUIRED
                  if all(r["legacy_error"][k]>0 for r in rows)}
        resolved = max(r["legacy_to_candidate"]["field"] for r in rows)>1e-11
        result[stage] = dict(rows=rows,historical_order=slopes,distinguishes_fields=resolved)
    return dict(schema="m2c-finite-endpoint-result-v1",field=field,planes=planes,
                historical_control_source=plan["source"],main_source=original["source"],
                main_temporal_gates=previous["passed"],stages=result,
                control_measured=all(r["distinguishes_fields"] for r in result.values()))


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("control",type=Path)
    p.add_argument("field",choices=("advection","stationary"))
    p.add_argument("planes",type=int,choices=(4,6))
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=compare(a.baseline,a.control,a.field,a.planes)
    a.output.write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
