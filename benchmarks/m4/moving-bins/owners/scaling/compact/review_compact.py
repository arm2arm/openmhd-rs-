"""Audit the seven Slurm jobs and replay anonymized compact prediction traces."""
import gzip
import json
from pathlib import Path
import re
import sys

from compact_run import (CASES, ORDER, PROBE, SOURCE, PROOF_ORDER, PROOF_PROBE, PROOF_SOURCE,
                         LOCAL_ORDER, LOCAL_PROBE, LOCAL_SOURCE, capture, compare, measure, require, sha)


HERE = Path(__file__).resolve().parent
REFERENCE = (HERE / "../../../../../../tests/reference/m3_compact_lloyd").resolve() / SOURCE[:10]


def collect(base):
    jobs = {}
    for entry in (base/"lloyd.jobs").read_text().splitlines():
        job, case, *_ = entry.split()
        require(case not in jobs, "duplicate allocation")
        require((base/f"lloyd-{job}.log").read_text().splitlines()[-1] == f"COMPLETE {job}",
                "missing Slurm completion")
        if case == "direct":
            rows = [(base/f"fault-{job}-{rank}.txt").read_text().strip() for rank in range(4)]
            jobs[case] = dict(job=int(job), probes=rows, binary=sha(base/"faults"))
            continue
        folder = base/f"lloyd-{job}"
        run = json.loads((folder/"run.json").read_bytes())
        require(run["job"] == int(job) and run["case"] == case and
                run["binary"] == sha(base/"driver") and run["affinity"] == sha(base/"affinity.py")
                and run["toolchain"] == (base/"toolchain").read_text().splitlines(), "job identity")
        nodes = {}
        for tag, part in run["runs"].items():
            require(sha(folder/tag) == part["checkpoint"], "changed native file")
            require(part["reports"] == [capture(folder, tag, i, nodes) for i in range(part["ranks"])],
                    "changed rank evidence")
            if part["ranks"] > 1 and tag != "prefix":
                serial = base/f"lloyd-{run['serial']}"/"serial"
                require(serial.read_bytes() == (folder/tag).read_bytes(), "changed serial image")
        jobs[case] = run
    return jobs


def resumed(part):
    totals = [0, 0]
    for rank, record in enumerate(part["reports"]):
        row = record["trace"][0].split()
        require(row[:2] == ["RESUME", str(rank)] and len(row) == 7, "resume witness")
        cells, pending, sent, received, outbound = map(int, row[2:])
        require(0 <= pending <= cells and sent == received == outbound == 0, "restarted ownership")
        totals[0] += cells
        totals[1] += pending
    require(totals[0] == 64 and totals[1] > 0, "missing pending ledger")
    return totals[1]


def summarize(jobs, *, owner_proofs=False, local=False, runner="4fd7716e135e1a53e5f1103dc61e342b134174303440904a0d883a31ebec4789"):
    # The first archive records the runner before the owner comparison was added.
    order = PROOF_ORDER if owner_proofs else ORDER
    probe = PROOF_PROBE if owner_proofs else PROBE
    source = PROOF_SOURCE if owner_proofs else SOURCE
    if local:
        order, probe, source = LOCAL_ORDER, LOCAL_PROBE, LOCAL_SOURCE
    require(set(jobs) == set(order) | {"direct"}, "missing case")
    require(len({v["job"] for v in jobs.values()}) == len(jobs), "duplicate job")
    require(jobs["direct"]["probes"] == [probe.format(i) for i in range(4)], "fault controls")
    require(all(re.fullmatch("[a-f0-9]{64}", s) for s in
                (jobs["direct"]["binary"], jobs["gas"]["binary"], jobs["gas"]["affinity"])),
            "binary or affinity hash")
    summary, serial = {}, {}
    for case, tags in order.items():
        side, ranks, _ = CASES[case]
        run = jobs[case]
        require(run["source"] == source and run["side"] == side and run["case"] == case
                and run["runner"] == runner and list(run["runs"]) == tags
                and all(run[k] == jobs["gas"][k] for k in ("binary", "affinity", "toolchain")),
                "solver or launch order")
        if ranks > 1:
            require(run["serial"] == jobs["gas" if side == 4 else "s8"]["job"], "serial parent")
        if case == "restart":
            require(run["prefix"] == jobs["prefix"]["job"], "restart parent")
        results = {}
        for tag, part in run["runs"].items():
            results[tag] = measure(case, tag, part, owner_proofs=owner_proofs, local=local)
            trace, _, item = results[tag]
            if ranks == 1:
                serial[side] = trace
                continue
            expected = serial[side]
            if case == "prefix":
                expected = expected[0][:2], []
            if case == "restart":
                item["pending"] = resumed(part)
                expected = expected[0][2:], []
            require(trace == expected, "different serial trajectory")
        summary[case] = compare(case, results, owner_proofs=owner_proofs, local=local)
    return summary


def archived():
    checks = REFERENCE/"checks.json"
    require(sha(checks) == "29978217b34f4ad388f766fbc1799d166e560c13229655741678c5be4a38d668",
            "build receipt")
    proof = json.loads(checks.read_bytes())
    for name, digest in {**proof["pins"], "release.json": proof["release"]}.items():
        require(sha(REFERENCE/name) == digest, "changed " + name)
    jobs = json.loads(gzip.decompress((REFERENCE/"slurm.json.gz").read_bytes()))
    native = json.loads((REFERENCE/"verified.json").read_bytes())
    motion = json.loads((REFERENCE/"release.json").read_bytes())
    require(proof["source"] == native["revision"] == motion["source"] == SOURCE
            and native["driver"] == jobs["gas"]["binary"]
            and native["faults"] == jobs["direct"]["binary"]
            and native["tests"] == {"library": 198, "mesh": 5, "mpi-tests": 28}
            and native["strict_library"] is False and native["new_warnings"] == 0,
            "changed native scope")
    require((proof["passed"], proof["failed"], proof["ignored"]) == (961, 0, 10)
            and all(c["status"] == 0 for c in proof["commands"])
            and motion["passed"] is True and len(motion["cases"]) == 10
            and len({c["workflow"] for c in motion["cases"].values()}) == 10
            and motion["orders"] == dict(periodic=[2.]*3, bounded=[2.]*3), "release scope")
    return jobs


if __name__ == "__main__":
    if len(sys.argv) == 1:
        result = summarize(archived())
        require(result == json.loads((REFERENCE/"slurm-summary.json").read_bytes()), "changed summary")
        print(result["irregular"], result["restart"])
    else:
        mode = sys.argv[2:]
        require(mode in ([], ["--owner-proofs"], ["--local-lloyd"]), "trial mode")
        results = collect(Path(sys.argv[1]))
        analysis = summarize(results, owner_proofs=mode == ["--owner-proofs"],
                             local=mode == ["--local-lloyd"], runner=sha(HERE/"compact_run.py"))
        Path("slurm.json.gz").write_bytes(gzip.compress(
            json.dumps(results, allow_nan=False).encode(), mtime=0))
        Path("slurm-summary.json").write_text(json.dumps(analysis, allow_nan=False, indent=2)+"\n")
