"""Reduce one F01 three-resolution ladder from original REANA outputs and per-cell arrays."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np

COMPACT_DONOR = "compact-curvature-corrected-donor-v1"
QUADRATIC_FACE = "quadratic-face-v1"
COMPACT_UPWIND_POINT = "compact-upwind-point-v1"
BLENDED_UPWIND_POINT = "blended-upwind-point-v1"
LOW_DISSIPATION_POINT = "low-dissipation-point-v1"
SCHEMAS = {
    None: ("openmhd-f01-evolution-v1", "openmhd-f01-ladder-v1"),
    COMPACT_DONOR: ("openmhd-f01-compact-donor-pilot-v1", "openmhd-f01-compact-donor-ladder-v1"),
    QUADRATIC_FACE: ("openmhd-f01-quadratic-face-v1", "openmhd-f01-quadratic-face-ladder-v1"),
    COMPACT_UPWIND_POINT: ("openmhd-f01-compact-upwind-point-v1", "openmhd-f01-compact-upwind-point-ladder-v1"),
    BLENDED_UPWIND_POINT: ("openmhd-f01-blended-upwind-point-v1", "openmhd-f01-blended-upwind-point-ladder-v1"),
    LOW_DISSIPATION_POINT: ("openmhd-f01-low-dissipation-point-v1", "openmhd-f01-low-dissipation-point-ladder-v1"),
}


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def observe(directory, n, *, compact_donor=False, transport=None):
    def read(name):
        return json.loads((directory/name).read_bytes())

    terminal, origin, report = map(read, ("terminal.json","service.json","result.json"))
    selection = report["selection"]
    need(terminal["status"]=="finished" and terminal["version"]==1 and terminal["id"]==origin["uuid"]
         and terminal["workflow"]==origin["workflow"], "original finished workflow")
    need(not compact_donor or transport is None, "specify one transport")
    profile = COMPACT_DONOR if compact_donor else transport
    need(profile in SCHEMAS and report["schema"] == SCHEMAS[profile][0]
         and ("transport" not in selection if profile is None else selection.get("transport") == profile),
         "registered F01 transport identity")
    need(selection["n"]==n and
         set(origin["outputs"])=={"observations.npz","result.json","native.stderr","trajectory.jsonl"},
         "level and artifact inventory")
    for path,receipt in origin["outputs"].items():
        body=(directory/path).read_bytes()
        pin=hashlib.sha256(body).hexdigest()
        need(pin==receipt["sha256"] and len(body)==receipt["bytes"],"original artifact "+path)
        if path!="result.json":
            need(report["artifacts"][path]==pin,"runner output provenance "+path)
    name = (selection["motion"],selection["mesh"],selection["mean"])
    shared = (name,selection["source"],selection["protocol"],selection["parent"],selection["binary_sha256"])
    proof = {"n":n,"uuid":origin["uuid"],"complete":report["complete"],"passed":report["passed"]}
    if not report["complete"]:
        need(report["passed"] is False,"incomplete physical case has a passing verdict")
        return shared,dict(proof,error=report["error"],detail=report["detail"])

    need(report["time"]==1. and report["steps"]>=1 and 0<report["min_dt"]<=report["max_dt"]<=1. and
         all(type(v) is bool for v in report["checks"].values()) and
         report["passed"]==all(report["checks"].values()),"full native crossing")
    count=n**3
    mean = {"zero":(0.,0.,0.),"imposed":(.3,-.2,.4)}[name[2]]
    with np.load(directory/"observations.npz",allow_pickle=False) as raw:
        keys={"initial_sites","initial_centroids","initial_volumes","centroid","volumes","initial_a","potential",
              "point_reference_a","initial_discrete_b","magnetic","volume_reference_b","dimensional_divergence"}
        need(set(raw.files)==keys,"exact raw native array inventory")
        arrays={k:raw[k] for k in keys}
    for k,arr in arrays.items():
        shape=(count,) if k in ("initial_volumes","volumes") else (count,3)
        need(arr.shape==shape and arr.dtype.kind=="f" and arr.dtype.itemsize==8 and np.isfinite(arr).all(),
             "finite three-dimensional data "+k)
    v=arrays["volumes"]
    v0=arrays["initial_volumes"]
    need(np.all(v>0) and np.all(v0>0) and abs(math.fsum(v)-1)<1e-10 and abs(math.fsum(v0)-1)<1e-10,
         "unit volumes at both endpoints")
    field=arrays["magnetic"]
    ref=arrays["volume_reference_b"]
    a=arrays["potential"]
    weight=math.fsum(v)
    dimensional=math.fsum(float(w)*math.dist(x,y) for w,x,y in zip(v,field,ref))/weight
    harmonic=math.fsum(float(w)*math.dist(y,mean) for w,y in zip(v,ref))/weight
    need(harmonic>0,"nonzero Fourier amplitude")
    rel=dimensional/harmonic
    def close(x,y):
        return math.isclose(x,y,rel_tol=3e-13,abs_tol=1e-14)
    need(close(rel,report["normalized_b_l1"]) and close(dimensional,report["dimensional_b_l1"]),
         "recomputed magnetic errors")
    a_drift=float(np.max(abs(a-arrays["initial_a"])))
    b_drift=float(np.max(abs(field-arrays["initial_discrete_b"])))
    need(a_drift==report["max_discrete_a_change"] and b_drift==report["max_discrete_b_change"],"actual drift")
    endpoint_residuals=[]
    for raw,vol,stat in ((field,v,"final_signed_mean_error"),(arrays["initial_discrete_b"],v0,"initial_signed_mean_error")):
        total=math.fsum(vol)
        errors=[math.fsum(x*y for x,y in zip(vol,raw[:,k]))/total-mean[k] for k in range(3)]
        need(all(close(x,y) for x,y in zip(errors,report[stat])),"compensated harmonic")
        endpoint_residuals.extend(errors)
    div=arrays["dimensional_divergence"]
    rms={}
    for k,name_div in enumerate(("cell_ls","face_mean","face_limited")):
        rms[name_div]=math.sqrt(math.fsum(float(w)*float(x)**2 for w,x in zip(v,div[:,k]))/weight)
        need(close(rms[name_div],report["divergence"][name_div]["rms"]),"dimensional divergence "+name_div)
    cross=[json.loads(line) for line in (directory/"trajectory.jsonl").read_bytes().splitlines()]
    need(cross[0]["time"]==0 and cross[0]["input_sha256"]==report["initial_input_sha256"] and
         cross[-1]["command"]=="finish" and int(cross[-1]["response"][1])==report["steps"] and
         float(cross[-1]["response"][2])==1.,"full original trajectory")
    if name[0]=="deforming":
        clock=0.;accepted=0
        for step in cross[1:-1]:
            need(step["from"]==clock and clock<step["target"]<=1. and len(step["input_sha256"])==64,
                 "chronological endpoint")
            answer=step["response"]
            if answer[0]=="at":
                need(float(answer[1])==step["target"],"accepted endpoint")
                clock=step["target"];accepted+=1
            else:
                need(answer[0]=="retry" and float(answer[1])==clock,"uncommitted retry")
        need(clock==1. and accepted==report["steps"],"all deformed Heun stages")
    else:
        need(len(cross)==3 and cross[1]["command"]=="steady" and float(cross[1]["response"][1])==1.,"steady crossing")
    return shared,dict(proof,relative_l1=rel,dimensional_l1=dimensional,dimensional_rms=rms,
                       max_reduced_a_drift=a_drift,max_b_drift=b_drift,steps=report["steps"],
                       max_stage_mean=report["max_component_mean_error_over_initial_scale"],
                       max_endpoint_mean=max(map(abs,endpoint_residuals))/math.tau,
                       reference_bound=report["reference_bound"])


def reduce(directory, *, compact_donor=False, transport=None):
    data=[observe(directory/("n"+str(n)),n,compact_donor=compact_donor,transport=transport) for n in (8,16,32)]
    family=data[0][0]
    need(all(key==family for key,_ in data),"mixed physical selection or native source")
    rows=[r for _,r in data]
    need(len({r["uuid"] for r in rows})==3,"three independent physical workflows")
    schema=SCHEMAS[COMPACT_DONOR if compact_donor else transport][1]
    result=dict(schema=schema,family=family[0],source=family[1],protocol=family[2],
                parent=family[3],binary_sha256=family[4],levels=rows,passed=False)
    if not all(r["complete"] for r in rows):
        return result
    values=[r["relative_l1"] for r in rows]
    pairs=[math.log2(a/b) if a>0 and b>0 else None for a,b in zip(values,values[1:])]
    slope=math.log2(values[0]/values[-1])/2 if min(values)>0 else None
    decreases={name:all(a["dimensional_rms"][name]>b["dimensional_rms"][name] for a,b in zip(rows,rows[1:]))
               for name in rows[0]["dimensional_rms"]}
    mean_gate=all(max(r["max_stage_mean"],r["max_endpoint_mean"])<=1e-9 for r in rows)
    if family[0][0]=="comoving":
        field_gate=all(r["max_reduced_a_drift"]<=1e-10 and r["max_b_drift"]<=1e-10 for r in rows)
    else:
        field_gate=slope is not None and slope>=1.8 and values[-1]<=.1
    return dict(result,adjacent_orders=pairs,finest_three_order=slope,field_passed=field_gate,
                mean_passed=mean_gate,strict_divergence_decrease=decreases,
                passed=bool(mean_gate and field_gate and all(decreases.values()) and all(r["passed"] for r in rows)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    profile=parser.add_mutually_exclusive_group()
    profile.add_argument("--compact-donor",action="store_true",help="evaluate the compact-donor pilot")
    profile.add_argument("--transport",choices=tuple(key for key in SCHEMAS if key != COMPACT_DONOR and key is not None),
                         help="evaluate a named point transport pilot")
    options=parser.parse_args()
    result=reduce(options.directory,compact_donor=options.compact_donor,transport=options.transport)
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
