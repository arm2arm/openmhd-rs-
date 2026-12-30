"""Verify retained hashes and compare MPI commits with every serial endpoint."""

import hashlib
import json
from pathlib import Path

from transfer import CASES, commit, digest, require

HERE = Path(__file__).resolve().parent
WHEEL = "0a8332884626994d9ef48da233dc7a0355f4868dd7ff59f078d5813a2935b930"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def audit():
    binaries = json.loads((HERE / "rows/provenance.json").read_bytes())["binaries"]
    hashes = {p.name: sha(p.read_bytes()) for p in HERE.glob("*.py")}
    hashes["mpi_runtime.py"] = sha((HERE.parents[2] / "reana/m3/mpi_runtime.py").read_bytes())
    hashes["mpi4py.whl"] = WHEEL
    jobs = set()
    references = {}
    for folder in ("preflight", "rows", "mpi", "affinity"):
        directory = HERE / folder
        meta = json.loads((directory / "provenance.json").read_bytes())
        for label, item in meta["runs"].items():
            require(item["name"] not in jobs, "duplicate workflow")
            jobs.add(item["name"])
            raw = (directory / (label + ".txt")).read_bytes()
            require(sha(raw) == item["archived_sha256"], label)
            require(sha(raw + b"\n"*item["trailing_lfs_removed"]) == item["output_sha256"], label)
            cpu = 4 if folder in ("mpi", "affinity") or label.endswith("4") else 1
            require(item["return_code"] == 0 and item["threads"] == 1 and
                    item["cpu"] == cpu and item["memory"] == "2Gi", label)
            hashes["solver"] = binaries["source-transfer-tests" if item["group"] == "isop1"
                                        else "source-transfer"]
            for name, value in item["inputs"].items():
                require(hashes[name] == value, name)
            if folder == "affinity":
                observation = json.loads(raw)
                previous = references.pop(label)
                require(len(set(observation["affinity"])) >= 4, "insufficient CPUs")
                require(item["args"][3:] == previous["args"] and
                        observation["output"] == previous["output_sha256"], label)
            elif cpu == 4:
                references[label] = item
    require(len(jobs) == 27 and not references, "campaign size")
    for case in CASES:
        ref = json.loads((HERE / "rows" / (case + "1.txt")).read_bytes())
        state = ref["start"]
        stamps = [digest(state)]
        for rows in ref["end"]["history"]:
            state = commit(state, rows)
            stamps.append(digest(state))
        require(stamps[-1] == digest(ref["end"]) == ref["restart"], case)
        require(stamps[2] == ref["middle"], case)
        data = (HERE / "mpi" / ("mpi" + case + ".txt")).read_text().splitlines()
        full, restart = map(json.loads, data)
        require(full == dict(case=case, size=4, digests=stamps, rejected=1), case)
        require(restart == dict(case=case, size=2, digests=stamps[2:], rejected=0), case)
        print(case, stamps[2], stamps[-1])


if __name__ == "__main__":
    audit()
