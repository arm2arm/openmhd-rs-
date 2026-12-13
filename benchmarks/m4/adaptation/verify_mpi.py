"""Verify the MPI checkpoint chain and rank-local work using REANA receipts."""
import gzip
import json
from pathlib import Path
import sys
from verify import HERE, review, require
import review_checks

NAMES = {"sp": (0, "pending"), "prefix": (2, "pending"),
         "serial": (0, "end"), "direct": (4, "end"), "restart": (4, "end")}


def check(records, base):
    require(set(records) == set(NAMES) and
            len({v["workflow"] for v in records.values()}) == 5, "distinct runs")
    work = {}
    for name, (ranks, stop) in NAMES.items():
        rec = records[name]
        job = dict(base, ranks=ranks, stop=stop)
        if name == "restart":
            job.update(pending=records["prefix"]["checkpoint"],
                       predecessor=records["prefix"]["workflow"])
        require(rec["case"] == job and rec["stderr"] == "" and rec["seconds"] > 0
                and len(rec["rows"]) == ranks, "segment identity")
        require(rec["checkpoint"] == records["sp" if stop == "pending" else "serial"]["checkpoint"],
                "serial mismatch")
        if not ranks:
            continue
        seen = set()
        shared = set()
        done = 0
        for line in rec["rows"]:
            parts = line.split()
            require(parts[0] == "ADAPT" and len(parts) == 12, "MPI row")
            rank, size, steps, count, received, pending = map(int, parts[1:7])
            pressure, gcl, budget = map(float, parts[7:10])
            faces, edits = map(int, parts[10:])
            require(size == ranks and count > 0 and received > 0 and
                    (pending > 0) == (stop == "pending") and pressure > 0
                    and 0 <= gcl <= 1e-12 and 0 <= budget <= 1e-10, "rank check")
            seen.add(rank)
            done += count
            shared.add((steps, pending, pressure, gcl, budget, faces, edits))
        require(seen == set(range(ranks)) and len(shared) == 1, "rank agreement")
        steps, pending, _, _, _, faces, edits = shared.pop()
        require(faces == done, "face coverage")
        work[name] = [steps, pending, faces, edits]
    p, r, d = (work[k] for k in ("prefix", "restart", "direct"))
    require(p[1] > 0 and r[1] == d[1] == 0 and p[3] == 1 and d[3] == 4 and d[0] == 16
            and all(p[k]+r[k] == d[k] for k in (0, 2, 3)), "restart work")
    return work


def extract(root, dest):
    receipt = review_checks.inspect(root, "ad-mpi")
    outputs, uid = review.outputs(root/"ad-mpi")
    build = review.read(outputs/"outputs/build.json")
    binary = (outputs/"outputs/adaptive-mpi.gz").read_bytes()
    base = dict(source=receipt["source"], parent=uid, binary=build["binary_sha256"],
                script=review.digest(HERE/"mpi_case.py"))
    require(review.sha(binary) == build["compressed"] and
            review.sha(gzip.decompress(binary)) == base["binary"], "MPI executable")
    records, states = {}, {}
    for name in NAMES:
        folder = root/("admp-"+name)
        out, workflow = review.outputs(folder)
        stage = folder/"stage"
        row = review.read(out/"report.json")
        require(row["case"] == review.read(stage/"case.json")
                and review.digest(stage/"case.py") == base["script"]
                and review.digest(stage/"adaptive-mpi.gz") == build["compressed"]
                and review.digest(stage/"mpi_runtime.py") == review.digest(root/"ad-mpi/stage/mpi_runtime.py"),
                "MPI staging")
        raw = gzip.decompress((out/"state.gz").read_bytes())
        require(review.sha(raw) == row["checkpoint"], "state hash")
        records[name] = dict(row, workflow=workflow)
        states[name] = raw
    work = check(records, base)
    predecessor = gzip.decompress((root/"admp-restart/stage/prefix.gz").read_bytes())
    require(states["sp"] == states["prefix"] == predecessor and
            states["serial"] == states["direct"] == states["restart"], "actual native bytes")
    report = dict(release=base, build=receipt, segments=records, work=work)
    (dest/"mpi.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


def replay(dest):
    report = review.read(dest/"mpi.json")
    release = report["release"]
    require(release["script"] == review.digest(HERE/"mpi_case.py")
            and release["source"] == report["build"]["source"]
            and release["source"].startswith(dest.name)
            and release["parent"] == report["build"]["workflow"], "MPI binding")
    require(report["work"] == check(report["segments"], release), "MPI accounting")
    print("Verified MPICH restart", report["work"])


if __name__ == "__main__":
    if len(sys.argv) == 3:
        extract(Path(sys.argv[1]), Path(sys.argv[2]))
    elif len(sys.argv) != 2:
        raise SystemExit("usage: verify_mpi.py [REANA_RESULTS] EVIDENCE")
    replay(Path(sys.argv[-1]))
