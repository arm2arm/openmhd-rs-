"""Verify the repeated 32³ timings and four-to-eight rank restart from the raw records."""
import json
from pathlib import Path
import re
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
sys.path.insert(0, str(HERE.parent))
import inspect_runs as owners
from inspect_runs import field, require, sha, v
import again
sys.path.insert(0, str(HERE.parents[1] / "batches"))
from replay import recover

CELLS = 32**3
SOLVER = "5c4bc3cc38617d678f2ba036a7d48cc4ba9968ad7eb796a8e762f8983f07868f"


def validate(key, record, blob, seed, original):
    n = int(key[-1])
    job = "om26-wrep30" + owners.VERSION + key + "-box.1"
    text = v.verify_receipt(record, owners.VERSION, job,
                            ["timeout", "900", "python3", "-B", "again.py", key], n, "12Gi")
    args = dict(original["inputs"])
    args["again.py"] = sha((HERE / "again.py").read_bytes())
    before = {}
    if key == "resume8":
        before = {name: sha(buf) for name, buf in seed.items()}
        digest = sha((RECORDS / "seed4.xz").read_bytes())
        args["previous.xz"] = digest
        require(f"INPUT {digest}" in text, "seed archive")
    require(record["inputs"] == args and args["solver"] == SOLVER, "job inputs")
    require(field(text, "BEFORE") == before and field(text, "COMMAND") == again.command(key), "command")
    require(text.splitlines()[-1] == "verified " + key, "incomplete run")
    ids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in ids) == list(range(n)) and
            len({pid for _, pid in ids}) == n, "MPI process set")
    for label, value in (("TEAM", "1"), ("BALANCE", "Counted")):
        ranks = re.findall(rf"^MPI_{label} (\d+) {value}$", text, re.MULTILINE)
        require(sorted(map(int, ranks)) == list(range(n)), label + " count")
    require(f"OUTPUT {sha(blob)} {len(blob)}" in text, "archive digest")
    files = v.wind.unpack(blob)
    end = "0.0101" if key == "seed4" else "0.010101"
    digests = field(text, "FILES")
    require(digests[f"a-{end}.bin"] == digests["restart.bin"], "snapshot")
    require({k: sha(b) for k, b in files.items()} ==
            {k: d for k, d in digests.items() if k.endswith(".tsv") or k == "restart.bin"}, "raw files")
    if key in again.DIRECT:
        prior = field(original["progress"], "FILES")
        require(set(prior) == set(digests) and
                all(prior[f] == digests[f] for f in prior if f != "history.tsv"), "fixed-layout digests")
    return files


def sample(record):
    lines = [line.split(maxsplit=9) for line in record["progress"].splitlines() if line.startswith("MPI_PHASE ")]
    payloads = {(r[1], r[9]): [int(r[i]) for i in [2, 4, 6, 7, 8]] for r in lines}
    require(len(lines) == len(payloads), "duplicate phase")
    def time(label):
        return max(int(r[3]) for r in lines if r[9] == label)
    return dict(max_source_ns=time("source step"), max_wind_ns=time("wind pairs"),
                affinity_cpus=field(record["progress"], "AFFINITY")), payloads


def report():
    parent = owners.report(False)
    require(parent == json.loads((HERE.parent / "results.json").read_bytes()), "parent study")
    jobs = json.loads((RECORDS / "runs.json").read_bytes())
    require(set(jobs) == again.CASES, "repeat matrix")
    originals = json.loads((owners.RECORDS / "large.json").read_bytes())
    raw = {k: v.wind.unpack((owners.RECORDS / (k + ".xz")).read_bytes()) for k in originals}
    packed = recover({key: raw["large" + key[-1]] for key in again.DIRECT}, RECORDS)
    timing = {}
    for ranks in ("4", "8"):
        name = "large" + ranks
        original = originals[name]
        ref, counts = sample(original)
        measures = [ref]
        for tag in ["second", "third"]:
            key = tag + ranks
            job = jobs[key]
            validate(key, job, packed[key], None, original)
            require(v.clock(job, [1, 2], CELLS) == parent["cases"][name]["bins"], "clock")
            current, repeated = sample(job)
            require(repeated == counts, "changed messages, calls or reductions " + key)
            measures.append(current)
        timing[name] = dict(trials=measures,
                            median_source_ns=median(s["max_source_ns"] for s in measures),
                            median_wind_ns=median(s["max_wind_ns"] for s in measures))
    seed = validate("seed4", jobs["seed4"], (RECORDS / "seed4.xz").read_bytes(), None, originals["large4"])
    first, sources, holes, births = v.audit(seed, 4, CELLS, 1.e-12, 0.01, 0.0101, sink=True,
                                           dense=True, particle_eta=float(v.case.ETA), wind=(0.25, 1.e8))
    v.check_history(seed, births, CELLS, 1)
    w = v.ledger(seed, first, sources, 1.e8, CELLS)
    require(first["steps"] == 1 and first["stars"] == CELLS, "seed count")
    resumed = validate("resume8", jobs["resume8"], (RECORDS / "resume8.xz").read_bytes(),
                       seed, originals["large8"])
    state, continuation = owners.measure("resume8", jobs["resume8"], resumed, CELLS, seed)
    reference, tables = owners.measure("large8", originals["large8"], raw["large8"], CELLS)
    state["bins"] = v.clock(jobs["seed4"], [1], CELLS) + state["bins"]
    require(len(state["bins"][-1]["dark"]) == 4, "four-level schedule")
    require(all(state[p] == reference[p] for p in ["hashes", "wind", "bins"]), "material and clocks")
    for table, prefix in zip(continuation, [sources, holes, births, w], strict=True):
        require(table[:len(prefix)] == prefix, "restart prefix")
    require(continuation[1:] == tables[1:], "hole, birth or wind table")
    state["max_relative_source_difference"] = v.compare_tables(continuation[0], tables[0])
    ratio = timing["large4"]["median_source_ns"] / timing["large8"]["median_source_ns"]
    return dict(timing=timing, source_ratio=ratio, seed=first, resumed=state)


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2, allow_nan=False))
