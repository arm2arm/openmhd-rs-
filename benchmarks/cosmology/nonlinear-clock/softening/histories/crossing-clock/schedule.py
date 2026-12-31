"""Generate ordinary and combined plans from the frozen one-way records."""
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent/"link-traces"
sys.path.insert(0,str(HERE.parent/"approaches"))
sys.path.insert(0,str(OLD))
from crossing import inventory, validate, EPS
from stage import digest, encode
from packet import require


def plans():
    folder = HERE.parent/"approaches"
    jobs = json.loads((folder/"baselines.json").read_bytes())
    for epoch in ("s1","s2"):
        base = epoch+"-refresh"
        job = jobs[base]
        plan = deepcopy(job["plan"])
        packet = (folder/"traces"/(base+".json.gz")).read_bytes()
        require(digest(packet) == json.loads(job["progress"])["trace"], "prior baseline")
        data = json.loads(gzip.decompress(packet))
        _, pairs = validate(plan,data)
        plan.pop("middle",None)
        yield base,deepcopy(plan)
        key = epoch+"-both"
        plan["key"] = key
        plan["command"].insert(8,"--delay-crossings")
        plan["originals"] = {"particles-0000.csv": plan["initial"],
                             "snapshots.csv": plan["originals"]["snapshots.csv"]}
        plan["sparse"] = {}
        old,new,inward,outward,_ = inventory(data)
        applied = bytes(map(max,inward,outward))
        entering = sum(b < EPS**2 for a,b in pairs.values())
        plan["counts"] = [entering,len(pairs)-entering]
        plan["retained"] = [[i+1,b,c] for i,(b,c) in enumerate(zip(new,applied)) if b != c]
        plan["population"] = [applied.count(i) for i in range(max(applied)+1)]
        plan["first"] = {name:digest(first(data[name])) for name in
                         ("block_trace.csv","block_impulses.csv","block_timesteps.csv")}
        yield key,plan


def first(text):
    return "".join(r for r in text.splitlines(keepends=True) if r.startswith("1,")).encode()


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    folder.mkdir(parents=True,exist_ok=False)
    for name,plan in plans():
        (folder/(name+".json")).write_bytes(encode(plan))
