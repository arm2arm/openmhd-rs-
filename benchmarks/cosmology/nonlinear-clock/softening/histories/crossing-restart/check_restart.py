"""Reconcile the direct block-clock restart against all native and sparse evidence."""
import argparse
import csv
import gzip
import json
import math
from pathlib import Path

from windows import HERE, OLD, plans, encode
from audit import check
from case import assigned, vector, FIELDS
from measure_restart import validate, inspect_clock, PARTICLES, CLOCK, SMALL
from packet import SIZE, require, digest, restore

SOURCE = "2cebb525e25368bc1b3177c47b0306bc65938153"


def load(file):
    return json.loads((HERE/file).read_bytes())


def controls():
    meta = load("controls.json")
    require(meta["source"]==SOURCE, "restart source")
    tests = []
    for jobs in meta["controls"].values():
        require(len({job["inputs"]["solver"] for job in jobs.values()})==1, "harness")
        for job in jobs.values():
            method = job["args"][4]
            check(job,["timeout","240","./solver","--exact",method,"--nocapture"],
                  {"solver":job["inputs"]["solver"]},1,"2Gi")
            require("test "+method+" ... ok" in job["progress"]
                    and "test result: ok. 1 passed; 0 failed" in job["progress"],method)
            tests.append(method)
    expected = {"block::crossing::checkpoint::tests::"+test for test in (
        "exact_restart_including_clipped_opening","reject_other_id_mass_position_or_momentum",
        "reject_mesh_epoch_background_and_policy_mismatches","invalid_file_never_replaces_live_history")}
    expected.update({"block::crossing::tests::rejected_step_preserves_one_reciprocal_delay",
                     "block::crossing::tests::changed_and_ordinary_steps_reset_history",
                     "block::endpoint_tests::tree_endpoint_drift_retry_and_global_step",
                     "block_checkpoint::tests::only_explicit_clock_switches",
                     "block_trace::tests::sparse_box_keeps_the_native_files_and_orders_samples"})
    require(set(tests)==expected and len(tests)==9,"control inventory")
    return meta["binary"]


def sparse(plan,data,rows):
    states = csv.DictReader(data["block_trace.csv"].splitlines())
    impulses = csv.DictReader(data["block_impulses.csv"].splitlines())
    last = {}
    worst = 0.
    for step,record in enumerate(rows,1):
        a,b = plan["scales"][step-1:step+1]
        held = {i:(new,old) for i,new,old in record["changes"]}
        for key in plan["selected"]:
            state = next(states)
            values = {k:vector(state,k) for k in FIELDS}
            expected = assigned(a,b,values["g0"],float(plan["command"][6]))
            if key in held:
                new,actual = held[key]
                require(new==expected,"trace proposal")
            else:
                actual = expected
            require((int(state["step"]),int(state["id"]),float(state["scale_start"]),
                     float(state["scale_end"]),int(state["bin"]))==(step,key,a,b,actual)
                    and all(math.isfinite(x) for v in values.values() for x in v),"trace values")
            if key in last:
                require(all(last[key][k+"1"]==values[k+"0"] for k in ("x","q","pm","g")),
                        "sparse continuity")
            last[key] = values
            kicks = []
            for j in range(len(record["bins"])):
                r = next(impulses)
                q = [float(r["dq"+axis]) for axis in "xyz"]
                require([int(r[k]) for k in ("step","id","pair_bin")]==[step,key,j]
                        and all(map(math.isfinite,q)) and (j>=actual or not any(q)), "pair ownership")
                kicks.append(q)
            start,end = values["q_open"],values["q_close"]
            scale = max(1.,math.hypot(*start),math.hypot(*end),sum(math.hypot(*v) for v in kicks))
            error = math.dist([math.fsum(v) for v in zip(*kicks)],[x-y for x,y in zip(end,start)])/scale
            require(error<=1.e-11,"impulse closure")
            worst = max(worst,error)
    require(next(states,None) is None and next(impulses,None) is None,"extra sparse record")
    return worst


def transferred(plan,packets,inputs):
    # Check the earlier opening against raw x and the independent bin inventory.
    packet = (packets/plan["packet"]).read_bytes()
    sidecar = packet[PARTICLES:]
    require(digest(packet)==plan["packed"] and digest(sidecar)==plan["resume"]
            and digest(restore(packet[:PARTICLES],plan["scales"][0]))==plan["initial"],
            "transferred state")
    proposals = inspect_clock(sidecar)
    epoch = plan["key"][:2]
    base = HERE.parent/"approaches"
    name = epoch+"-refresh"
    old = json.loads((base/"baselines.json").read_bytes())[name]
    raw = (base/"traces"/(name+".json.gz")).read_bytes()
    require(digest(raw)==json.loads(old["progress"])["trace"],"previous openings")
    require(proposals==bytes.fromhex(json.loads(gzip.decompress(raw))["bins"])[:SIZE],
            "opening proposals")
    if inputs:
        original = (inputs/old["plan"]["packet"]).read_bytes()
        require(digest(original)==old["plan"]["packed"],"starting packet")
        coords = memoryview(sidecar)[88+SIZE:-32]
        require(all(coords[24*i:24*i+24]==original[8+48*i:32+48*i] for i in range(SIZE)),
                "all opening positions")


def record(binary,job,plan,packets,inputs):
    key = plan["key"]
    require(job["plan"]==plan,"case "+key)
    expected_inputs = {"solver":binary,"plan.json":digest(encode(plan)),"packed.bin":plan["packed"],
              "adaptive_run.py":digest((HERE.parents[2]/"adaptive_run.py").read_bytes()),
              "measure_restart.py":digest((HERE/"measure_restart.py").read_bytes()),
              "packet.py":digest((OLD/"packet.py").read_bytes())}
    check(job,["timeout","960","python3","-B","measure_restart.py"],expected_inputs,8,"20Gi")
    report = json.loads(job["progress"])
    content = (HERE/"traces"/(key+".json.gz")).read_bytes()
    n = len(plan["scales"])-1
    expected = set(SMALL) | {f"particles-{i:04}.csv" for i in range(n+1)}
    expected.update(f"clock-{i:04}.bin" for i in range(1,n+1))
    require(report["key"]==key and report["binary"]==binary and digest(content)==report["trace"]
            and plan["originals"].items()<=report["files"].items() and set(report["files"])==expected
            and all(len(h)==64 for h in report["files"].values()) and len(report["drift"])==n
            and all(0<=v<1.e-10 for v in report["drift"]),"case records")
    data = json.loads(gzip.decompress(content))
    require(all(digest(s.encode())==report["files"][k] for k,s in data.items()),"retained logs")
    result = validate(plan,data)
    error = sparse(plan,data,result)
    if "resume" in plan and packets:
        transferred(plan,packets,inputs)
    timing = dict(wall=report["wall_seconds"],cpu=report["user_seconds"]+report["system_seconds"],
                  peak_mib=report["peak_kib"]/1024)
    require(min(timing.values())>0,"timing")
    snapshots = list(csv.DictReader(data["snapshots.csv"].splitlines()))
    return dict(steps=result,drift=max(report["drift"]),impulse_error=error,
                cost=timing,snapshots=snapshots)


def summarize(packets,inputs):
    binary = controls()
    results = {}
    for resumed,file in ((False,"continuous.json"),(True,"resumed.json")):
        jobs = load(file)
        specs = dict(plans(resumed))
        require(set(jobs)==set(specs),"job inventory")
        for key,plan in specs.items():
            results[key] = record(binary,jobs[key],plan,packets,inputs)
    for epoch in ("s1","s2"):
        full = results[epoch+"-full"]
        resume = results[epoch+"-resume"]
        require(resume["steps"]==full["steps"][1:],"decision equality")
        expected = [dict(row,step=str(i),snapshot=str(i)) for i,row in enumerate(full["snapshots"][1:])]
        require(resume["snapshots"]==expected,"snapshot epochs or redshifts")
    return dict(cases=results,checkpoint_bytes=CLOCK,transport_bytes=CLOCK+PARTICLES)


def table(summary):
    print("history","interval","entry","exit","held","bins","scheduled_kicks",sep="\t")
    for key,record in summary["cases"].items():
        for i,m in enumerate(record["steps"],1):
            print(key,i,m["inward"],m["outward"],m["held"],
                  ",".join(map(str,m["bins"])),m["scheduled"],sep="\t")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--packets",type=Path)
    cli.add_argument("--inputs",type=Path)
    cli.add_argument("--table",action="store_true")
    args = cli.parse_args()
    if args.inputs and not args.packets:
        cli.error("--inputs requires --packets")
    summary = summarize(args.packets,args.inputs)
    if args.table:
        table(summary)
    else:
        print(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False))
