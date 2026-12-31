"""Replay each native archive and compare its physical state and distributed gravity costs."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
sys.path.insert(0, str(HERE.parent))
import inspect_runs as owners
from inspect_runs import field, require, sha, v
import execute_case as launch
sys.path.insert(0, str(HERE.parents[1] / "batches"))
from replay import recover

REV = "086945429"
SOLVER = "ee32f2305fe57d2b9893eee586b42d47c8d7b5e156ff1e03d1962eee6acacabd"
UNITS = "d7e0f97c64662667a73d82ec25dfce474d69db3c283df2176265ab2796bec85a"
SEED = HERE.parent / "repeat/evidence/seed4.xz"
TESTS = {
    "force": ("single_pass::potential_and_force_follow_ids_on_the_first_partition", 4),
    "work": ("single_pass::supplied_work_is_kept_on_each_rank", 4),
    "clocks": ("single_pass::new_and_empty_owners_keep_trajectories_and_bins", 5),
    "mixed": ("single_pass::mixed_policies_are_rejected_collectively", 3),
    "policies": ("measured_and_counted_boundaries_give_the_same_forces", 4),
    "trajectory": ("trajectories_keep_every_bit_for_any_rank_and_worker_count", 8),
}


def group(phase, names):
    doc = json.loads((RECORDS / (phase+".json")).read_bytes())
    require(doc["revision"].startswith(REV) and doc["unit_solver"] == UNITS and
            set(doc["runs"]) == set(names) and doc["profile"] == "release" and
            doc["codegen_units"] == 16 and doc["lto"] == "off", phase+" identity")
    return {k: dict(r, source=doc["revision"]) for k, r in doc["runs"].items()}


def workflow(key):
    return "om26-cgsp30"+REV[:8]+key+"-test.1"


def controls():
    jobs = group("unit", TESTS)
    for key, (test, cpu) in TESTS.items():
        args = ["./solver", "--exact", test, "--nocapture"]
        record = jobs[key]
        text = v.verify_receipt(record, REV, workflow(key), args, cpu, "4Gi")
        require(record["inputs"] == {"solver": UNITS} and "test "+test+" ... ok" in text
                and "1 passed; 0 failed" in text, key)
    return len(jobs)


def base(key):
    if key == "resume8":
        return HERE.parent / "repeat/evidence/resume8.xz"
    return owners.RECORDS / (("direct8" if key in launch.SMALL else "large"+key[-1])+".xz")


def profiles(text, n, steps):
    ranks = list(range(n))
    rss = re.findall(r"^MPI_PEAK (\d+) (\d+)$", text, re.MULTILINE)
    require(sorted(int(i) for i, _ in rss) == ranks and all(int(v) > 0 for _, v in rss), "VmHWM")
    result = dict(peak_bytes=max(int(b) for _, b in rss))
    phases = [line.split(maxsplit=9) for line in text.splitlines() if line.startswith("MPI_PHASE ")]
    for name in ("all", "source step", "mass refresh", "source cells", "wind pairs"):
        subset = [row for row in phases if row[-1] == name]
        require(sorted(int(r[1]) for r in subset) == ranks, "rank inventory "+name)
        times = []
        tx = rx = calls = 0
        for row in subset:
            count, ns, inv, remote, sent, got, red = map(int, row[2:9])
            require(count == (1 if name == "all" else steps) and ns >= remote and ns > 0
                    and min(inv, remote, sent, got, red) >= 0, "phase values "+name)
            times.append(ns)
            tx += sent
            rx += got
            calls += inv
        require(tx == rx, "word balance "+name)
        result[name] = dict(max_ns=max(times), sent_bytes=8*tx, peer_calls=calls)
    return result


def read(key, record, blob, mpi):
    n = int(key[-1])
    args = ["timeout", "900", "python3", "-B", "execute_case.py", key]
    text = v.verify_receipt(record, REV, workflow(key), args, n, "12Gi")
    paths = [HERE/"execute_case.py", HERE.parent/"box.py", HERE.parents[1]/"wind.py",
             HERE.parents[2]/"particle-blocks/driver/case.py"]
    inputs = {p.name: sha(p.read_bytes()) for p in paths}
    inputs.update({"solver": SOLVER, "mpi.tar": mpi})
    seed = None
    if key == "resume8":
        inputs["previous.xz"] = sha(SEED.read_bytes())
        require("INPUT "+inputs["previous.xz"] in text, "seed hash")
        seed = v.wind.unpack(SEED.read_bytes())
    require(field(text, "BEFORE") == {s: sha(b) for s, b in (seed or {}).items()}, "old files")
    require(record["inputs"] == inputs and field(text, "COMMAND") == launch.command(key), "inputs")
    require(text.splitlines()[-1] == "verified "+key, "incomplete run")
    ids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in ids) == list(range(n)) and
            len({pid for _, pid in ids}) == n, "MPI process set")
    for label, value in (("TEAM", "1"), ("BALANCE", launch.policy(key))):
        ranks = re.findall(rf"^MPI_{label} (\d+) {value}$", text, re.MULTILINE)
        require(sorted(map(int, ranks)) == list(range(n)), label+" count")
    require(f"OUTPUT {sha(blob)} {len(blob)}" in text, "archive digest")
    files = v.wind.unpack(blob)
    raw = field(text, "FILES")
    require(raw["a-0.010101.bin"] == raw["restart.bin"], "snapshot")
    require({k: sha(b) for k, b in files.items()} ==
            {k: d for k, d in raw.items() if k.endswith(".tsv") or k == "restart.bin"}, "raw files")
    return files, seed, profiles(text, n, 1 if seed else 2)


def report(small):
    result = dict(tests=controls(), cases={}, pairs={})
    jobs = group("small", launch.SMALL)
    if not small:
        jobs.update(group("large", launch.LARGE))
    old = json.loads((owners.RECORDS / "small.json").read_bytes())["direct8"]
    mpi = old["inputs"]["mpi.tar"]
    wall = set(json.loads((RECORDS/"wall.json").read_bytes()))
    require(wall == set(jobs) or (small and wall == launch.SMALL | launch.LARGE), "elapsed cases")
    prior = {key: v.wind.unpack(base(key).read_bytes()) for key in wall}
    blobs = recover(prior, RECORDS)
    for key, job in sorted(jobs.items()):
        data, seed, performance = read(key, job, blobs[key], mpi)
        cells = 4096 if key in launch.SMALL else 32768
        if key in launch.SMALL:
            baseline, entry = "direct8", old
        else:
            baseline = "large"+key[-1]
            entry = json.loads((owners.RECORDS / "large.json").read_bytes())[baseline]
        reference, tables = owners.measure(baseline, entry,
            v.wind.unpack((owners.RECORDS/(baseline+".xz")).read_bytes()), cells)
        state, history = owners.measure(key, job, data, cells, seed)
        if seed:
            run = json.loads((SEED.parent/"runs.json").read_bytes())["seed4"]
            state["bins"] = v.clock(run, [1], cells) + state["bins"]
        require(all(state[p] == reference[p] for p in ["hashes", "wind", "bins"]), key+" physical rows")
        require(history[1:] == tables[1:], key+" holes, births and wind")
        state["max_relative_source_difference"] = v.compare_tables(history[0], tables[0])
        require(state["wind"]["events"] > 0 and state["wind"]["pending_j"] > 0, "inactive wind")
        result["cases"][key] = dict(state=state, profile=performance)
    for size, n in [("small", "8")]+([] if small else [("big", "4"), ("big", "8")]):
        a, b = [result["cases"][size+p+n]["profile"] for p in ("base", "once")]
        result["pairs"][size+n] = {
            k: {"time_ratio": a[k]["max_ns"]/b[k]["max_ns"],
                "sent_reduction": 1-b[k]["sent_bytes"]/a[k]["sent_bytes"]}
            for k in ("mass refresh", "source step", "all")}
    if not small:
        result["lower_refresh_traffic"] = all(result["pairs"][key]["mass refresh"]["sent_reduction"] > 0
                                             for key in ("big4", "big8"))
    return dict(result, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small", action="store_true")
    print(json.dumps(report(parser.parse_args().small), sort_keys=True, indent=2, allow_nan=False))
