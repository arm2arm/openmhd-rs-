"""Recheck the eight-rank trials, including unmodified physical records after restart."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
sys.path.insert(0, str(HERE.parent))
import verify as v
from verify import require, sha
import box

VERSION = "6d7d74ae"


def field(text, label):
    values = [s[len(label)+1:] for s in text.splitlines() if s.startswith(label + " ")]
    require(len(values) == 1, label + " count")
    return json.loads(values[0])


def read(key, record, seed):
    n = int(key[-1])
    job = "om26-wo30" + VERSION + key + "-box.1"
    text = v.verify_receipt(record, VERSION, job, ["timeout", "900", "python3", "-B", "box.py", key],
                            n, "12Gi")
    for path in [HERE / "box.py", HERE.parent / "wind.py", v.PREVIOUS / "case.py"]:
        require(record["inputs"][path.name] == sha(path.read_bytes()), "launcher input")
    require(field(text, "COMMAND") == box.command(key) and text.splitlines()[-1] == "verified " + key,
            key + " invocation")
    before = field(text, "BEFORE")
    if key in box.READS:
        digest = sha((v.RECORDS / "seed2.xz").read_bytes())
        require(record["inputs"]["previous.xz"] == digest and "INPUT " + digest in text, "seed")
        expected = seed.copy()
        if key == "stale8":
            expected["winds.tsv"] = expected["winds.tsv"][:-1]
        require(before == {f: sha(raw) for f, raw in expected.items()}, "seed inventory")
    else:
        require(before == {}, "fresh folder")
    if key == "stale8":
        require("invalid MPI source history" in text and "REFUSED stale8 unchanged" in text and
                before == field(text, "AFTER") and "OUTPUT " not in text, "stale ledger")
        return None
    ids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
    require(sorted(int(i) for i, _ in ids) == list(range(n)) and
            len({pid for _, pid in ids}) == n, "MPI process set")
    for label, value in (("TEAM", "1"), ("BALANCE", "Counted")):
        ranks = re.findall(rf"^MPI_{label} (\d+) {value}$", text, re.MULTILINE)
        require(sorted(map(int, ranks)) == list(range(n)), label + " count")
    raw = (RECORDS / (key + ".xz")).read_bytes()
    require(f"OUTPUT {sha(raw)} {len(raw)}" in text, "packed data")
    files = v.wind.unpack(raw)
    digests = field(text, "FILES")
    require(set(files) == {s for s in digests if s.endswith(".tsv") or s == "restart.bin"},
            "history inventory")
    require(all(sha(b) == digests[s] for s, b in files.items()), "raw files")
    require(digests["restart.bin"] == digests["a-0.010101.bin"], "snapshot")
    return files


def measure(key, record, files, cells, seed=None):
    resumed = key == "resume8"
    n = int(key[-1])
    state, sources, holes, births = v.audit(files, n, cells, 1.e-12, 0.01, 0.010101,
                                            sink=True, dense=True, particle_eta=float(v.case.ETA),
                                            wind=(0.25, 1.e8))
    require(state["steps"] == 2 and state["stars"] == 2*cells and sources[0]["stars"] == cells,
            "step and star counts")
    v.check_history(files, births, cells, 2, seed)
    winds = v.ledger(files, state, sources, 1.e8, cells)
    steps = [2] if resumed else [1, 2]
    bins = v.clock(record, steps, cells)
    state["bins"] = bins
    if key == "launch1":
        # The older reference job predates the affinity report.
        return state, (sources, holes, births, winds)
    costs = v.traffic(record, n, len(steps), require_offers=True)
    text = record["progress"]
    phases = [line.split(maxsplit=9) for line in text.splitlines() if line.startswith("MPI_PHASE ")]
    for label in ["wind pairs", "source step"]:
        records = [row for row in phases if row[-1] == label]
        require(len(records) == n and all(int(row[2]) == len(steps) for row in records), label)
        costs[label] = dict(max_ns=max(int(r[3]) for r in records),
                            sent_bytes=sum(int(r[6]) for r in records)*8)
    require(costs["sent_bytes"] == costs["wind pairs"]["sent_bytes"], "wind payload")
    receipt = record["receipt"].splitlines()
    state.update(costs=costs, affinity_cpus=field(text, "AFFINITY"),
                 cpu_max=receipt[3], memory_max=receipt[4], ranks=n, gas_cells=cells)
    return state, (sources, holes, births, winds)


def report(small):
    original, prior = v.receipts()
    jobs = json.loads((RECORDS / "small.json").read_bytes())
    require(set(jobs) == box.SMALL, "small job set")
    if not small:
        large = json.loads((RECORDS / "large.json").read_bytes())
        require(set(large) == box.LARGE, "large job set")
        jobs.update(large)
    for name in ("solver", "mpi.tar"):
        require(len({r["inputs"][name] for r in jobs.values()}) == 1, "mixed " + name)
    reference, tables = measure("launch1", prior["launch1"], original["launch1"], 4096)
    states, histories = {}, {}
    for key, record in jobs.items():
        data = read(key, record, original["seed2"])
        if data is None:
            continue
        seed = original["seed2"] if key == "resume8" else None
        cells = 32768 if key in box.LARGE else 4096
        states[key], histories[key] = measure(key, record, data, cells, seed)
    first_births = [b for b in histories["resume8"][2] if b["step"] == 1]
    require(first_births == [b for b in tables[2] if b["step"] == 1], "seed births")
    states["resume8"]["bins"] = v.clock(prior["seed2"], [1]) + states["resume8"]["bins"]
    for index, field_name in [(0, "sources.tsv"), (1, "holes.tsv"), (3, "winds.tsv")]:
        previous = v.rows(original["seed2"][field_name])
        require(histories["resume8"][index][:len(previous)] == previous, "restart prefix " + field_name)
    for key, state in states.items():
        target = states["large4"] if key in box.LARGE else reference
        other = histories["large4"] if key in box.LARGE else tables
        require(all(state[p] == target[p] for p in ["hashes", "wind", "bins"]), key + " physical tables")
        require(histories[key][1:] == other[1:], key + " holes, births and wind")
        state["max_relative_source_difference"] = v.compare_tables(histories[key][0], other[0])
    return dict(cases=states, refused=["stale8"])


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--small", action="store_true")
    print(json.dumps(report(parser.parse_args().small), sort_keys=True, indent=2, allow_nan=False))
