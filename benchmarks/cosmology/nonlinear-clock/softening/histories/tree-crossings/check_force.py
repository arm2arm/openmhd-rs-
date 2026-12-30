"""Reconcile the second proposals, then examine the crossed static forces."""
import argparse
import gzip
import json
import math
from pathlib import Path

from check_tree import HERE, OLD, TREES, controls, load, summarize, encode, check
from force_plans import specifications
from force_probe import TARGETS, proposal
from packet import SIZE, digest, require
from tree_case import inspect_clock


def extract(folder):
    archive = {}
    for key in ["direct",*TREES]:
        job = load("continuous.json")[key]
        report = json.loads(job["progress"])
        raw = (folder/key/"native/clock-0002.bin").read_bytes()
        require(digest(raw)==report["files"]["clock-0002.bin"],"last clock hash")
        vector = inspect_clock(raw,key!="direct")
        midpoint = (folder/key/"restart.bin").read_bytes()
        require(digest(midpoint)==report["restart"],"midpoint hash")
        positions = b"".join(midpoint[j:j+24] for j in range(8,8+48*SIZE,48))
        require(positions==raw[88+SIZE:-32],"all opening positions")
        archive[key] = dict(header=raw[:88].hex(),bins=vector.hex(),source=digest(raw))
    return archive


def proposals():
    archive = json.loads(gzip.decompress((HERE/"proposals.json.gz").read_bytes()))
    result = {}
    jobs = load("continuous.json")
    cases = summarize()["cases"]
    for key in ["direct",*TREES]:
        source = json.loads(jobs[key]["progress"])["files"]["clock-0002.bin"]
        record = archive[key]
        require(record["source"]==source,"clock identity")
        vector = bytes.fromhex(record["bins"])
        require(len(vector)==SIZE and max(vector)<=12,"vector")
        result[key] = vector
        step = cases[key]["steps"][1]
        applied = bytearray(vector)
        for i,b,c in step["changes"]:
            require(applied[i-1]==b,"held proposal")
            applied[i-1] = c
        require([applied.count(i) for i in range(max(applied)+1)]==step["bins"],"applied counts")
    require(result["direct"]==result["open"]==result["tight"],"small-angle comparison")
    return result


def fields():
    jobs = load("forces.json")
    binary = controls()
    held = proposals()
    known = {}
    result = {}
    for key,p,_ in specifications():
        state,model = key.split("-")
        job = jobs[key]
        packed = known.setdefault(state,job["plan"]["packed"])
        require(job["plan"]==dict(p,packed=packed),"input or settings")
        inputs = {"solver":binary,"plan.json":digest(encode(job["plan"])),"packed.bin":packed,
                  "packet.py":digest((OLD/"packet.py").read_bytes()),
                  "force_probe.py":digest((HERE/"force_probe.py").read_bytes())}
        check(job,["timeout","960","python3","-B","force_probe.py"],inputs,8,"20Gi")
        report = json.loads(job["progress"])
        raw = (HERE/"fields"/(key+".json.gz")).read_bytes()
        require(digest(raw)==report["trace"] and report["binary"]==binary and
                report["key"]==key and len(report["forces"])==64,"force record")
        data = json.loads(gzip.decompress(raw))
        vector = bytes.fromhex(data["bins"])
        require(len(vector)==SIZE and max(vector)<=12,"bin size")
        if state==model:
            require(vector==held[model],"matched full proposal vector")
        changed = [i+1 for i,(a,b) in enumerate(zip(held["direct"],vector)) if a!=b]
        start,end = p["scales"]
        targets = {}
        for i in TARGETS:
            g = data["targets"][str(i)]
            norm = math.hypot(*g)
            level = proposal(norm,start,end)
            require(len(g)==3 and math.isfinite(norm) and level==vector[i-1],"measured norm")
            lower = min(held[m][i-1] for m in ("direct","quad"))
            width = (math.log(end)-math.log(start))/2**lower
            bound = 2*.00125*.02*start**3 * (100**2*(.308/end**3+.692))/width**2
            targets[i] = (level,norm,bound,1e6*(norm/bound-1.),g)
        result[key] = (changed,targets)
    require(set(result)==set(jobs),"force jobs")
    return result


def report():
    print("positions","gravity","id","bin","norm","threshold","above_threshold_ppm","changed_ids","gx","gy","gz",sep="\t")
    for key,(changed,targets) in fields().items():
        for i,(level,norm,bound,delta,g) in targets.items():
            print(*key.split("-"),i,level,f"{norm:.12g}",f"{bound:.12g}",f"{delta:.7g}",
                  ",".join(map(str,changed)) or "-",*g,sep="\t")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--extract",type=Path)
    args = cli.parse_args()
    if args.extract:
        print(json.dumps(extract(args.extract),sort_keys=True))
    else:
        report()
