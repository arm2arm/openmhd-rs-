"""Replay each MPI restart, all unit receipts and the measured checkpoint phases."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE/"evidence"
sys.path.insert(0, str(HERE.parent/"domains"))
import check as previous
from check import field, require, v, sha, old, cosmic_profile
import cosmic_groups

REV = "6c280ce04"
UNITS = "e5a3a7eed16ed9a11790d1c16c5e0a2381ae93e7ece7da39f09c5335ceaff8a3"
SOLVER = "58cd915fce47ddac0ffd33331eda0d2c4557acfacb96d6125a3036d273a01574"


def read(path):
    return json.loads(path.read_bytes())


def identity(doc, binary):
    require(doc["revision"].startswith(REV) and doc["solver"] == binary
            and doc["platform"] == "x86_64-unknown-linux-gnu" and doc["profile"] == "release"
            and doc["lto"] == "off" and doc["codegen_units"] == 16, "build")


def workflow(case):
    return "om26-c3ck30"+REV[:8]+case.replace("_", "-")+"-test.1"


def controls():
    doc = read(RECORDS/"controls.json")
    identity(doc, UNITS)
    root = HERE.parents[4]/"crates/galaxy-sim/src/cosmic/stars/checkpoint/divided"
    prefix = "cosmic::stars::checkpoint::divided::pages::"
    tests = {k: prefix+sub+"::"+k for sub, path in (("tests", root/"pages.rs"),
                                                     ("transfers", root/"pages/transfers.rs"))
             for k in re.findall(r"#\[test\]\s*fn (\w+)\(", path.read_text())}
    require(len(tests) == 8 and doc["runs"].keys() == tests.keys(), "control inventory")
    for key, name in tests.items():
        record = doc["runs"][key]
        text = v.verify_receipt(dict(record, source=doc["revision"]), REV, workflow(key),
                                ["./solver", "--exact", name, "--nocapture"], 1, "2Gi")
        require(record["inputs"] == {"solver": UNITS} and "test "+name+" ... ok" in text
                and "1 passed; 0 failed" in text, key)
    return len(tests)


def requests(raw):
    """Count complete transfers implied by page layout, excluding retries and the header."""
    meta, bodies = cosmic_groups.snapshot(raw)
    n = meta["ranks"]
    ng, nd, ns = (len(bodies[k]) for k in ("gas", "dark", "stars"))
    require(raw[:8] == b"C3part03", "wind version")
    def bounds(r):
        return min(ng, ((ng+1023)//1024*r//n)*1024), nd*r//n, ns//n*r+min(r, ns % n)
    pages = batches = size = peak = 0
    for rank in range(n):
        for start, end, width in zip(bounds(rank), bounds(rank+1), (120, 56, 112), strict=True):
            rows = end-start
            np = (rows+255)//256
            pages += np
            batches += (np+31)//32
            size += rows*width+32*np
            peak = max(peak, min(rows, 8192)*width+min(np, 32)*32)
    require(size+2048 == len(raw) and peak < 1024**2, "layout or buffer cap")
    return dict(header_bytes=2048, data_bytes=size, pages=pages, previous_writes=2*pages,
                batch_writes=batches, max_request_bytes=peak)


def compare(key, doc, base, archive):
    n = int(key[-1])
    record = doc["runs"][key]
    args = ["timeout", "900", "python3", "-B", "execute_case.py", key]
    text = v.verify_receipt(dict(record, source=doc["revision"]), REV, workflow(key), args, n, "12Gi")
    prior = base["runs"][key]
    require(record["inputs"] == dict(prior["inputs"], solver=SOLVER)
            and field(text, "COMMAND") == old.launch.command(key)
            and field(text, "BEFORE") == field(prior["progress"], "BEFORE")
            and text.rstrip().endswith("verified "+key), "matched inputs and driver")
    ranks = re.findall(rf"^SOURCE rank=(\d+) size={n} pid=\d+$", text, re.MULTILINE)
    require(sorted(map(int, ranks)) == list(range(n)), "MPI inventory")
    require(f"OUTPUT {sha(archive)} {len(archive)}" in text, "recovered archive")
    rows = v.wind.unpack(archive)
    before, after = field(prior["progress"], "FILES"), field(text, "FILES")
    require(before.keys() == after.keys()
            and all(before[k] == after[k] for k in after if k != "history.tsv")
            and after["restart.bin"] == after["a-0.010101.bin"]
            and {k: sha(b) for k, b in rows.items()} ==
                {k: b for k, b in after.items() if k.endswith(".tsv") or k == "restart.bin"},
            "physical checkpoint and tables")
    result = cosmic_profile.read(text)
    baseline = cosmic_profile.read(prior["progress"])
    for k in ("ranks", "threads", "domains", "balance"):
        require(baseline[k] == result[k], "layout "+k)
    ph, ref = result["phases"], baseline["phases"]
    extra = {"checkpoint rows", "checkpoint sync"}
    if key == "resume8":
        extra.add("checkpoint read")
    require(set(ph) == set(ref) | extra, "profile coverage")
    for phase in ref:
        for label in ("min_calls", "max_calls", "sent_bytes", "received_bytes",
                      "max_peer_calls", "reduced_words_by_rank"):
            require(ph[phase][label] == ref[phase][label], "changed MPI traffic "+phase)
    for phase in extra:
        count = 1 if phase == "checkpoint read" else ref["save checkpoint"]["max_calls"]
        require(ph[phase]["min_calls"] == ph[phase]["max_calls"] == count
                and not ph[phase]["max_peer_calls"] and ph[phase]["max_ns"] > 0, "time "+phase)
    elapsed = {key: phase["max_ns"]/1.e9 for key, phase in ph.items()
               if key in extra or key in ("all", "save checkpoint", "load checkpoint")}
    return dict(ranks=n, domains=result["domains"], seconds=elapsed,
                peak_rank_bytes=result["peak_rank_bytes"], save_count=ph["save checkpoint"]["max_calls"],
                previous_save=ref["save checkpoint"]["max_ns"]/1.e9,
                checkpoint=after["restart.bin"], file=requests(rows["restart.bin"]))


def report(small):
    result = dict(controls=controls(), cases={})
    doc = read(RECORDS/"runs.json")
    identity(doc, SOLVER)
    baseline = read(previous.RECORDS/"runs.json")
    names = {"smallonce8", "bigonce4", "bigonce8", "resume8"}
    require(set(doc["runs"]) == names or small and set(doc["runs"]) == {"smallonce8"},
            "four original layouts")
    packed = old.recover({k: v.wind.unpack(old.base(k).read_bytes()) for k in doc["runs"]}, RECORDS)
    for name in sorted(packed):
        if not small or name == "smallonce8":
            result["cases"][name] = compare(name, doc, baseline, packed[name])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--small", action="store_true")
    print(json.dumps(report(parser.parse_args().small), indent=2, sort_keys=True, allow_nan=False))
