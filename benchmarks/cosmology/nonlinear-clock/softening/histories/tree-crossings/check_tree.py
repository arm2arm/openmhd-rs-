"""Reconcile the reciprocal tree clock against all native and sparse evidence."""
import argparse
import csv
import gzip
import json
import math

from tree_windows import HERE, OLD, plans, encode, TREES
from audit import check
from case import assigned, vector, FIELDS
from tree_case import validate, PARTICLES, CLOCK, small
from packet import require, digest

SOURCE = "e2a7aead56acf53c7b713f89c00b016f2c0f86e9"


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
    expected = {
        "block::tree_crossings::periodic_pair_holds_and_releases_after_tree_restart",
        "block::tree_crossings::reject_force_model_mismatch_even_when_its_acceleration_matches",
        "block::tree_crossings::corrupted_tree_clock_preserves_impulse_and_history",
        "block::tree_crossings::tree_groups_are_counted_and_cache_can_be_rebuilt",
        "block::tree_crossings::opened_mixed_clock_matches_direct_pair_coverage",
        "block::crossing::checkpoint::tests::exact_restart_including_clipped_opening",
        "block::crossing::checkpoint::tests::invalid_file_never_replaces_live_history",
        "block::endpoint_tests::sparse_trace_does_not_change_mixed_tree_steps",
        "block::endpoint_tests::tree_endpoint_drift_retry_and_global_step",
        "split::tree::tests::bins_cover_each_unordered_pair_once_and_preserve_reciprocity",
        "block_checkpoint::tree_example_writes_only_requested_files",
        "block_checkpoint::tests::only_explicit_clock_switches",
        "block_trace::tests::sparse_box_keeps_the_native_files_and_orders_samples"}
    require(set(tests)==expected and len(tests)==13,"control inventory")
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
            expected = assigned(a,b,values["g0"],float(plan["command"][plan["command"].index("--block-step")+1]))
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


def record(binary,job,plan):
    key = plan["key"]
    require(job["plan"]==plan,"case "+key)
    expected_inputs = {"solver":binary,"plan.json":digest(encode(plan)),"packed.bin":plan["packed"],
              "adaptive_run.py":digest((HERE.parents[2]/"adaptive_run.py").read_bytes()),
              "tree_case.py":digest((HERE/"tree_case.py").read_bytes()),
              "packet.py":digest((OLD/"packet.py").read_bytes())}
    check(job,["timeout","960","python3","-B","tree_case.py"],expected_inputs,8,"20Gi")
    report = json.loads(job["progress"])
    content = (HERE/"traces"/(key+".json.gz")).read_bytes()
    n = len(plan["scales"])-1
    expected = set(small(plan)) | {f"particles-{i:04}.csv" for i in range(n+1)}
    if plan["hold"]:
        expected.update(f"clock-{i:04}.bin" for i in range(1,n+1))
    require(report["key"]==key and report["binary"]==binary and digest(content)==report["trace"]
            and plan["originals"].items()<=report["files"].items() and set(report["files"])==expected
            and all(len(h)==64 for h in report["files"].values()) and len(report["drift"])==n
            and all(0<=v<1.e-10 for v in report["drift"]),"case records")
    data = json.loads(gzip.decompress(content))
    require(all(digest(s.encode())==report["files"][k] for k,s in data.items()),"retained logs")
    result = validate(plan,data)
    error = sparse(plan,data,result)
    prep = [int(x["preparation_ns"]) for x in csv.DictReader(data.get("crossings.csv","").splitlines())]
    timing = dict(wall=report["wall_seconds"],cpu=report["user_seconds"]+report["system_seconds"],
                  peak_mib=report["peak_kib"]/1024)
    require(min(timing.values())>0,"timing")
    snapshots = list(csv.DictReader(data["snapshots.csv"].splitlines()))
    return dict(steps=result,drift=max(report["drift"]),impulse_error=error,
                cost=timing,preparation_ns=prep,snapshots=snapshots)


def summarize(continuous_only=False):
    binary = controls()
    results = {}
    for resumed,file in ((False,"continuous.json"),(True,"resumed.json")):
        if resumed and continuous_only:
            break
        jobs = load(file)
        specs = dict(plans(resumed))
        require(set(jobs)==set(specs),"job inventory")
        for key,plan in specs.items():
            results[key] = record(binary,jobs[key],plan)
    require(results["direct"]["steps"] == results["open"]["steps"],
            "open tree should reproduce direct masks, bins and coverage without groups")
    if not continuous_only:
        for tag in TREES:
            full = results[tag]
            resume = results[tag+"-resume"]
            require(resume["steps"]==full["steps"][1:],"decision equality")
            expected = [dict(row,step=str(i),snapshot=str(i)) for i,row in enumerate(full["snapshots"][1:])]
            require(resume["snapshots"]==expected,"snapshot epochs or redshifts")
    return dict(cases=results,checkpoint_bytes=CLOCK,transport_bytes=CLOCK+PARTICLES)


def table(summary):
    print("history","interval","entry","exit","held","bins","scheduled_kicks","exact","groups",sep="\t")
    for key,record in summary["cases"].items():
        for i,m in enumerate(record["steps"],1):
            print(key,i,m["inward"],m["outward"],m["held"],
                  ",".join(map(str,m["bins"])),m["scheduled"],m["exact"],m["groups"],sep="\t")


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--continuous-only",action="store_true")
    cli.add_argument("--table",action="store_true")
    args = cli.parse_args()
    summary = summarize(args.continuous_only)
    if args.table:
        table(summary)
    else:
        print(json.dumps(summary,indent=2,sort_keys=True,allow_nan=False))
