"""Replay the comparison and account for communication on each rank."""
from pathlib import Path
import json
import sys

from common import N, digest, read
from compare import compare, need


def audit():
    receipt = json.loads(Path("comparison.json").read_bytes())
    for file, key in (("compare.py", "code"), ("common.py", "common")):
        read(file, receipt[key])
    manifest = json.loads(read("cases.json", receipt["manifest"]))
    verified = compare(manifest)
    verified.update({k: receipt[k] for k in ("manifest", "code", "common")})
    need(verified == receipt and receipt["passed"], "comparison changed")
    profiles, clocks, summaries = [], {}, {}
    for case, meta in sorted(manifest["cases"].items()):
        result = json.loads(read(case+".json", meta["result"]))
        plan = result["plan"]
        for file in ("run.py", "baseline.py", "execute.py", "mpi_runtime.py"):
            read(file, plan["inputs"][file])
        workflow = meta["workflow"]
        expected = "om26-mclock-"+meta["plan"][:10]+"-"+case
        need(workflow["status"] == "finished" and workflow["name"] == expected, "workflow")
        if "rejected" in result:
            continue
        physical = read(case+".bin", result["physical"])
        for key, raw in (("native", physical[:8*(6+23*N)]),
                         ("comoving", physical[8*(6+23*N):8*(6+26*N)]),
                         ("magnetic", physical[8*(6+26*N):])):
            need(digest(raw) == result[key], key+" record")
        clocks[case] = result["clock"]
        summaries[case] = dict(min_thermal=result["min_thermal"], heat=result["energy"],
                               final=result["history"][-1], seed=plan["seed"])
        for leg, call in enumerate(result["calls"], 1):
            ranks = call["ranks"]
            expected = 1 if len(result["calls"]) == 2 else 2
            for rank, record in enumerate(call["profiles"]):
                need(record["rank"] == rank and record["peak_bytes"] > 0, "rank profile")
                if plan["action"] == "reference":
                    continue
                rows = record["layouts"]
                own = 1024*((4*(rank+1))//ranks - (4*rank)//ranks)
                need(rows and all(n == N and m == own and own <= g <= N and own <= h <= N
                                  for n, m, g, h in rows), "field layout")
                phases = record["phases"]
                steps, nanos, count, comm, tx, rx, reductions = phases["magnetic step"]
                need(steps == expected and nanos > 0 and
                     (ranks == 1 or min(tx, rx) > 0), "step profile")
                profiles.append(dict(case=case, leg=leg, rank=rank, ranks=ranks,
                              steps=steps, owned=own, peak_field_rows=max(r[2] for r in rows),
                              peak_ring_rows=max(r[3] for r in rows), peak_bytes=record["peak_bytes"],
                              elapsed_ns=nanos, calls=count, communication_ns=comm,
                              sent_words=tx, received_words=rx, reduced_words=reductions))
    need(len(profiles) == 28 and len(summaries) == 12, "profile coverage")
    return dict(binary=manifest["binary"], source=manifest["revision"],
                comparison=digest(Path("comparison.json").read_bytes()),
                profiles=profiles, clocks=clocks, summaries=summaries)


if __name__ == "__main__":
    raw = (json.dumps(audit(), sort_keys=True, indent=2, allow_nan=False)+"\n").encode()
    if sys.argv[1:] == ["--record"]:
        Path("profiles.json").write_bytes(raw)
    need(raw == Path("profiles.json").read_bytes(), "profile table changed")
    print("RESULT", digest(raw))
