"""Summarize complete independent M01 and M02 physical workflow measurements."""
import argparse
import json
import math
from pathlib import Path

from records import require


def registered(family):
    if family=="m01":
        return {f"rigid-{n}-{mesh}":["rigid",str(n),mesh] for n in (4,8) for mesh in ("regular","product")} | {
            f"rates-{n}-{bound}-{h}":["rates",str(n),bound,str(h)]
            for n in (4,8) for bound in ("bounded","periodic") for h in (256,512,1024,2048)}
    require(family=="m02","unknown scientific family")
    return {f"shear-{n}-{s}":["shear",str(n),str(s)] for n in (4,8) for s in (10,20,40)}


def orders(values):
    if not all(x>0 and math.isfinite(x) for x in values):
        return None
    return [math.log2(a/b) for a,b in zip(values,values[1:])]


def summarize(family, rows):
    expected=registered(family)
    require(set(rows)==set(expected), "incomplete original physical family")
    origins=set()
    pipeline=set()
    failed=[]
    for k,args in expected.items():
        row=rows[k]
        require(row["arguments"]==args and len(row["raw_sha256"])==64 and
                len(row["case_sha256"])==64 and row["uuid"] not in origins,"original case provenance")
        origins.add(row["uuid"])
        pipeline.add((row["source"],row["protocol"],row["build_uuid"],row["binary_sha256"]))
        if not row["complete"] or not row["metrics"]["passed"]:
            failed.append(k)
        if row["complete"]:
            require(row["metrics"]["arguments"]==args and
                    row["metrics"]["passed"]==all(row["metrics"]["checks"].values()),"physical measurements")
    require(len(pipeline)==1,"mixed executable or validation protocol")
    data=dict(schema="openmhd-motion-ladders-v1",family=family,origins=sorted(origins),
              source_and_build=next(iter(pipeline)),failed_cases=sorted(failed),orders={},passed=False)
    if failed:
        return data
    passed=True
    if family=="m01":
        for n in (4,8):
            for bound in ("bounded","periodic"):
                chosen=[rows[f"rates-{n}-{bound}-{h}"]["metrics"]["volume_difference_error"]
                        for h in (256,512,1024,2048)]
                slope=orders(chosen)
                data["orders"][f"{n}-{bound}"]=dict(errors=chosen,orders=slope)
                passed &= slope is not None and all(1.8<=p<=2.2 for p in slope) and chosen[-1]<=1e-7
    else:
        for n in (4,8):
            for stat,minimum in (("euler_correction",1.8),("heun_correction",2.8),("heun_raw",2.8)):
                chosen=[rows[f"shear-{n}-{j}"]["metrics"]["maxima"][stat] for j in (10,20,40)]
                slope=orders(chosen)
                data["orders"][f"{n}-{stat}"]=dict(maxima=chosen,orders=slope)
                passed &= slope is not None and all(p>=minimum for p in slope)
    data["passed"]=passed
    return data


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("family",choices=("m01","m02"))
    ap.add_argument("input",type=Path)
    args=ap.parse_args()
    result=summarize(args.family,json.loads(args.input.read_bytes()))
    print(json.dumps(result,indent=2,sort_keys=True,allow_nan=False))
