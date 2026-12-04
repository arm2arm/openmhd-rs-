"""Independently compare the acquired outputs of one scientific family across MPI layouts."""
import csv
import hashlib
import io
import json
import math
import statistics
import tarfile
from pathlib import Path

def require(condition, label):
    if not condition:
        raise ValueError(label)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def byteset(path):
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        require(all(p.isfile() and "/" not in p.name for p in members)
                and len({p.name for p in members})==len(members), "archive structure")
        return {p.name:archive.extractfile(p).read() for p in members}

def end_rows(body):
    rows = list(csv.reader(io.StringIO(body.decode())))
    return [rows[0], *[r for r in rows[1:] if r[0]==rows[-1][0]]]


def compare_topologies(rows, science, identity):
    groups = {}
    for row in rows:
        case = row["case"]
        if case["reference"]:
            continue
        mode = case.get("halo", "sparse")
        node_count = case["nodes"]
        layouts = groups.setdefault(mode, {})
        require(node_count not in layouts, "one case per topology and halo mode")
        layouts[node_count] = row
    require(groups, "measured inter-node layouts")
    comparisons = {}
    for mode, layouts in groups.items():
        require(set(layouts) == {1, 2}, "one- and two-node pair for each halo mode")
        one, two = layouts[1], layouts[2]
        placement = {"nodes", "slurm_nodes", "writer_node"}
        require({k: v for k, v in one["case"].items() if k not in placement}
                == {k: v for k, v in two["case"].items() if k not in placement}
                and set(one["case"]["slurm_nodes"]) < set(two["case"]["slurm_nodes"]),
                "the paired layout changes only the node placement")
        require(science[one[identity]] == science[two[identity]], "inter-node output or ownership mismatch")
        require(all(math.isfinite(row["seconds"]) and row["seconds"] > 0 for row in (one, two)),
                "positive topology timings")
        comparisons[mode] = dict(one_node_job_id=one[identity], two_node_job_id=two[identity],
                                 one_node_median_seconds=one["seconds"], two_node_median_seconds=two["seconds"],
                                 two_node_time_ratio=two["seconds"] / one["seconds"])
    return comparisons


def main():
    plan=json.loads(Path("comparison.json").read_bytes())
    rows=[]
    science={}
    scheduler = plan.get("scheduler", "reana")
    flavor = plan["kind"]
    require(scheduler in ("reana", "slurm"), "known scheduler")
    identity = "job_id" if scheduler == "slurm" else "uuid"
    require(len({k[identity] for k in plan["cases"]})==len(plan["cases"]), "unique case executions")
    for i,item in enumerate(plan["cases"]):
        rp=Path(f"case-{i}.json")
        ap=Path(f"case-{i}.tar.gz")
        result=json.loads(rp.read_bytes())
        c=result["case"]
        require(item["result_sha256"]==sha(rp.read_bytes()) and
                item["archive_sha256"]==result["archive_sha256"]==sha(ap.read_bytes()),"acquired output identity")
        require(c["label"]==plan["label"] and c["source"]==plan["source"] and
                c["binary_sha256"]==plan["exe"] and c["parent"]==plan["parent"],"different numerical source")
        files=byteset(ap)
        require({p:sha(v) for p,v in files.items() if p!="ownership.csv"}==result["scientific"], "scientific files")
        science[item[identity]]=files
        rows.append(dict(**{identity: item[identity]},case=c,seconds=result["median_seconds"],
                         min_seconds=min(s["wall_seconds"] for s in result["samples"]),
                         max_seconds=max(s["wall_seconds"] for s in result["samples"]),
                         steps=len(result["samples"]),diagnostics=result["diagnostics"],
                         affinity=result["affinity"],cpu_max=result["cpu_max"],
                         median_rank_compute_wall=statistics.median(max(r["elapsed"] for r in s["ranks"]) for s in result["samples"]),
                         halo_bytes=sum(r["halo"] for r in result["samples"][0]["ranks"]),
                         work=[r["work"] for r in result["samples"][0]["ranks"]]))
        if flavor == "topology":
            from slurm_layout import placements

            log = Path(f"case-{i}.log").read_bytes()
            require(sha(log) == result["stdout_stderr_sha256"], "original Slurm rank log")
            observed = placements(log.decode(), c)
            require(len(observed) == len(result["samples"])
                    and all(observed[j] == sample["rank_placements"]
                            for j, sample in enumerate(result["samples"])), "verified Slurm rank placement")
            rows[-1]["rank_placements"] = [observed[j] for j in range(len(observed))]
            rows[-1]["inputs"] = result["inputs"]
    require(flavor in ("strong", "weak", "restart") or
            (flavor in ("layout", "topology") and scheduler == "slurm"), "known comparison kind")
    if flavor == "layout":
        require(all(not row["case"]["reference"] for row in rows), "one solver across timed layouts")
        baselines = [row for row in rows if (row["case"]["ranks"], row["case"]["threads"]) == (1, 1)]
        require(len(baselines) == 1, "one timed single-rank, single-thread baseline")
        ref = baselines[0]
    else:
        ref=next(row for row in rows if row["case"]["reference"]) if flavor!="weak" else rows[0]
    expected=science[ref[identity]]
    for row in rows:
        c=row["case"]
        if flavor=="weak":
            require(c.get("scaling")=="weak" and c["threads"]==1 and c["ranks"] in (1,2,4), "weak scaling identity")
        elif flavor=="restart":
            actual=science[row[identity]]
            require(expected["checkpoint.bin"]==actual["checkpoint.bin"], "restart checkpoint byte mismatch")
            for name,body in expected.items():
                if name.endswith(".csv"):
                    require(end_rows(body)==end_rows(actual[name]) if c["family"]=="gravity"
                            else body==actual[name], "restart final state "+name)
        else:
            for name,body in expected.items():
                if name!="ownership.csv":
                    require(body==science[row[identity]][name], "layout mismatch "+name+" "+row[identity])
        row["speedup_vs_reference"]=ref["seconds"]/row["seconds"]
        base=next((r for r in rows if not r["case"]["reference"] and r["case"]["ranks"]==1
                   and r["case"]["threads"]==1),None)
        if base:
            row["relative_to_mpi_1x1"]=base["seconds"]/row["seconds"]
    out=dict(label=plan["label"],kind=flavor,source=plan["source"],parent=plan["parent"],binary_sha256=plan["exe"],
             cases=rows, **{"reference_" + identity: ref[identity]},
             comparison_sha256=sha(Path("comparison.json").read_bytes()))
    if scheduler == "slurm":
        out["scheduler"] = scheduler
    if flavor == "topology":
        require(all(row["inputs"] == ref["inputs"] for row in rows), "identical inter-node fixture bytes")
        out["topology_comparisons"] = compare_topologies(rows, science, identity)
    Path("verified.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")

if __name__=="__main__":
    main()
