"""Verify the MPI comparison from its original inputs and tabulate step profiles.

Run inside an unpacked measurement archive. No native solver or network needed.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys

from compare import compare, read


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def audit():
    receipt = json.loads(Path("comparison.json").read_bytes())
    read("compare.py", receipt["code"])
    manifest = json.loads(read("cases.json", receipt["manifest"]))
    verified = compare(manifest)
    verified.update(code=receipt["code"], manifest=receipt["manifest"])
    require(verified == receipt and receipt["passed"], "comparison changed")
    plan = manifest["cases"]
    profiles = []
    for case in sorted(plan):
        run = json.loads(read(case+".json", plan[case]["result"]))
        config = run["plan"]
        require(digest("run.py") == config["inputs"]["run.py"], "runner mismatch")
        require(sha256((json.dumps(config, sort_keys=True, indent=2)+"\n").encode()).hexdigest()
                == plan[case]["plan"], "case definition")
        workflow = plan[case]["workflow"]
        require(workflow["status"] == "finished", "missing terminal status")
        require(workflow["name"] == "om26-m561-"+plan[case]["plan"][:10]+"-"+case,
                "wrong case receipt")
        if case.startswith("invalid-"):
            require(run["calls"][-1]["exit"] != 0, "missing failure")
            continue
        direct = not case.startswith("from-")
        expected = 0 if case.endswith("reference") else 2 if direct else 1
        require(len(run["calls"]) == (1 if direct else 2), "missing leg")
        require(config["seed"] == (0. if case.startswith("zero-") else 1e-14), "seed")
        for leg, call in enumerate(run["calls"]):
            size = config["ranks"] if direct or leg else config["first"]
            require(call["ranks"] == size and len(call["profiles"]) == size and
                    call["exit"] == 0, "missing rank")
            for rank, record in enumerate(call["profiles"]):
                require(record["rank"] == rank and record["peak_bytes"] > 0, "rank profile")
                if not expected:
                    continue
                rows = record["layouts"]
                own = 1024 * ((4*(rank+1))//size - (4*rank)//size)
                require(rows and all(n == 4096 and m == own and (size == 1 or
                        (g < n and h < n)) for n,m,g,h in rows), "field layout")
                steps, nanos, calls, comm, tx, rx, reductions = record["phases"]["magnetic step"]
                require(steps == expected and nanos > 0 and
                        (size == 1 or min(tx,rx) > 0), "step profile")
                profiles.append(dict(case=case, leg=leg+1, rank=rank, ranks=size,
                    steps=steps, owned=own, peak_field_rows=max(r[2] for r in rows),
                    peak_stencil_rows=max(r[3] for r in rows),
                    peak_process_bytes=record["peak_bytes"], elapsed_ns=nanos, calls=calls,
                    communication_ns=comm, sent_words=tx, received_words=rx, reduced_words=reductions))
    return dict(binary=manifest["binary"], source=manifest["revision"],
                comparison=digest("comparison.json"), profiles=profiles)


if __name__ == "__main__":
    raw=(json.dumps(audit(), sort_keys=True, indent=2)+"\n").encode()
    if len(sys.argv) == 2 and sys.argv[1] == "--record":
        Path("profiles.json").write_bytes(raw)
    require(raw == Path("profiles.json").read_bytes(), "profile table changed")
    print("RESULT", sha256(raw).hexdigest())
