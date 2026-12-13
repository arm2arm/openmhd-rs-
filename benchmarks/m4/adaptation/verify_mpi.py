"""Verify the MPI checkpoint chain and rank-local work using REANA receipts."""
import gzip
import json
from pathlib import Path
import sys
from verify import HERE, review, require
import review_checks

NAMES = {"sp": (0, "pending"), "prefix": (2, "pending"),
         "serial": (0, "end"), "direct": (4, "end"), "restart": (4, "end")}


def check(records, base, balanced, joint=False):
    require(set(records) == set(NAMES) and
            len({v["workflow"] for v in records.values()}) == 5, "distinct runs")
    work = {}
    for name, (ranks, stop) in NAMES.items():
        rec = records[name]
        prefix = stop == "pending"
        if joint:
            stop = "split" if prefix else "joint"
        job = dict(base, ranks=ranks, stop=stop)
        if name == "restart":
            job.update(pending=records["prefix"]["checkpoint"],
                       predecessor=records["prefix"]["workflow"])
        require(rec["case"] == job and rec["stderr"] == "" and rec["seconds"] > 0
                and len(rec["rows"]) == ranks, "segment identity")
        require(rec["checkpoint"] == records["sp" if prefix else "serial"]["checkpoint"],
                "serial mismatch")
        if not ranks:
            continue
        seen = set()
        shared = set()
        done = 0
        counts = []
        for line in rec["rows"]:
            parts = line.split()
            require(len(parts) == 12 and parts[0] == ("JOINT" if joint else "ADAPT"), "MPI row")
            rank, size, steps, count, received, marker = map(int, parts[1:7])
            # The gas-only checkpoint carries pending flux. The shared
            # gravity checkpoint is synchronized and records the owner count.
            if joint:
                require(marker == (65 if prefix else 64), "gravity checkpoint catalog")
            else:
                require(marker == (32 if prefix else 0), "uncommitted gas ledger")
            pressure, gcl, budget = map(float, parts[7:10])
            faces, edits = map(int, parts[10:])
            require(size == ranks and count > 0 and received > 0 and
                    pressure > 0
                    and 0 <= gcl <= 1e-12 and 0 <= budget <= 1e-10, "rank check")
            seen.add(rank)
            done += count
            counts.append(count)
            shared.add((steps, marker, pressure, gcl, budget, faces, edits))
        require(seen == set(range(ranks)) and len(shared) == 1, "rank agreement")
        steps, marker, _, _, _, faces, edits = shared.pop()
        if joint:
            require(steps == 4*edits, "four hydro ticks per gravity window")
        require(faces == done, "face coverage")
        if balanced:
            require(max(counts)-min(counts) <= steps, "unbalanced face work")
        work[name] = [steps, marker, faces, edits]
    p, r, d = (work[k] for k in ("prefix", "restart", "direct"))
    require(p[3] == 1 and d[3] == 4 and d[0] == 16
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
    balanced = not base["source"].startswith("3616148cd5")
    joint = records["serial"]["case"]["stop"] == "joint"
    work = check(records, base, balanced, joint)
    predecessor = gzip.decompress((root/"admp-restart/stage/prefix.gz").read_bytes())
    require(states["sp"] == states["prefix"] == predecessor and
            states["serial"] == states["direct"] == states["restart"], "actual native bytes")
    report = dict(release=base, build=receipt, segments=records, work=work, balanced=balanced)
    if joint:
        report["gravity"] = True
        audit_gravity(dest, base)
    (dest/"mpi.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


def audit_gravity(dest, base):
    checks = review.read(dest/"checks.json")
    require(all(checks[k]["source"] == base["source"] and
                checks[k]["tests"]["passed"] >= n for k, n in
                [("motion-build", 2), ("kdk-solver", 4)]), "joint solver checks")
    gravity = review.read(dest/"gravity.json")
    require(gravity["release"]["source"] == base["source"] and
            gravity["measurements"]["same_restart"] and
            "centroid_reference" in gravity["measurements"], "joint serial comparison")


def newton(dest):
    report = review.read(dest/"newton.json")
    hashes = report["sha256"]
    key = "ad"+dest.name
    require(report["revision"].startswith(dest.name) and hashes["driver"] == report["binary"],
            "Slurm binary")
    checks = report["hashes"]
    require(checks[key+".sh"] == review.digest(HERE/"parallel.sh") and
            checks["adapt-parallel.py"] == review.digest(HERE/"parallel.py") and
            checks["affinity.py"] == review.digest(HERE.parents[1]/"cosmology/planar-gas/slurm/affinity.py"),
            "Slurm inputs")
    case, = report["cases"]
    for part in ("prefix", "restart", "direct"):
        rec = case[part]
        stop = "pending" if part == "prefix" else "end"
        lo, hi = rec["work_range"]
        counts = rec["rank_face_counts"]
        require(len(counts) == rec["ranks"] and sum(counts) == rec["work"] and
                (min(counts), max(counts)) == (lo, hi), "rank workloads")
        require(rec["same_as_serial"] and rec["ranks"] == (4 if part == "prefix" else 48)
                and rec["ranks"]*rec["threads"] == 96 and 0 < lo <= hi and hi-lo <= rec["events"]
                and rec["pressure"] > 0 and 0 <= rec["budget"] <= 1e-10 and 0 <= rec["gcl"] <= 1e-12
                and rec["pending"] == (32 if part == "prefix" else 0)
                and rec["edits"] == {"prefix": 1, "restart": 3, "direct": 4}[part]
                and rec["checkpoint"] == hashes["adaptive/"+part] == hashes["adaptive/reference-"+stop],
                "Newton rank and hash checks")
    for item in ("edits", "events", "work"):
        require(case["direct"][item] == case["prefix"][item]+case["restart"][item],
                "Newton segment accounting")
    require(case["direct"]["edits"] == 4 and case["direct"]["events"] == 16,
            "Newton run length")
    print("Verified Newton rank and checkpoint report", report["slurm_job"])


def replay(dest):
    if (dest/"newton.json").is_file():
        newton(dest)
    report = review.read(dest/"mpi.json")
    release = report["release"]
    require(release["script"] == review.digest(HERE/"mpi_case.py")
            and release["source"] == report["build"]["source"]
            and release["source"].startswith(dest.name)
            and release["parent"] == report["build"]["workflow"], "MPI binding")
    balanced = not release["source"].startswith("3616148cd5")
    joint = report.get("gravity", False)
    if joint:
        audit_gravity(dest, release)
    require(report.get("balanced", False) == balanced and
            report["work"] == check(report["segments"], release, balanced, joint), "MPI accounting")
    print("Verified MPICH restart", report["work"])


if __name__ == "__main__":
    if len(sys.argv) == 3:
        extract(Path(sys.argv[1]), Path(sys.argv[2]))
    elif len(sys.argv) != 2:
        raise SystemExit("usage: verify_mpi.py [REANA_RESULTS] EVIDENCE")
    replay(Path(sys.argv[-1]))
