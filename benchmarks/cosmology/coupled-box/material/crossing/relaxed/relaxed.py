#!/usr/bin/env python3
"""Compare the two fixed gas-relaxation releases to the original accepted histories."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
BASE = HERE.parent
if (BASE/"crossing.py").is_file():
    sys.path[:0] = [str(BASE), str(BASE.parent), str(BASE.parent/"collision"), str(BASE.parent/"precursor")]
import compare
import crossing as c
import stopped
from crossing import require


ENDS = (128, 192)


def key(clock, end):
    return f"relaxed-64-{clock}-{end}"


def inventory(meta, files, through):
    binary = meta["binaries"]["sheet-force"]
    require(through in ENDS and meta["profile"] == "release" and meta["codegen_units"] == 16
            and meta["lto"] == "off" and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and re.fullmatch("[0-9a-f]{64}", binary), "release identity")
    names = {k for k, v in meta["runs"].items() if k.startswith("relaxed-") or "relaxed" in v["args"]}
    groups = [{key(clock, stop) for clock in c.CLOCKS for stop in ENDS if stop <= end}
              for end in ENDS if end >= through]
    require(names in groups and {k+".txt.gz" for k in names} == set(files), "missing relaxed history")
    return binary


def packet(packed, job, binary, clock, end):
    require(clock in c.CLOCKS and end in ENDS and job["inputs"] == {"solver": binary}
            and job["args"] == ["timeout", "1800", "./solver", "relaxed", "64", str(clock), str(end)]
            and job["return_code"] == 0 and job["compression"] == "gzip"
            and job["memory"] == "2Gi" and job["cpu"] == job["threads"] == 1
            and job["resources"][:2] == ["x86_64", "1"] and job["resources"][-1] == "2147483648"
            and job["trailing_lfs_removed"] in (0, 1), "relaxation command")
    require(sha256(packed).hexdigest() == job["archived_sha256"], "archive digest")
    raw = gzip.decompress(packed)+b"\n"*job["trailing_lfs_removed"]
    require(sha256(raw).hexdigest() == job["output_sha256"], "native digest")
    c.split(raw, 64, clock, end)
    return raw


def reference(meta, reports, clock, end):
    name = c.key(64, clock, end)
    job = meta["runs"][name]
    record = reports[end]["cases"][name]
    require(all(record[k] == job[k] for k in ("archived_sha256", "output_sha256")),
            "original receipt")
    binary = meta["binaries"]["sheet-force"]
    packed = (BASE/"rows"/(name+".txt.gz")).read_bytes()
    if name == stopped.FAILED:
        before = reference(meta, reports, clock, 128)
        raw, prefix = stopped.partial(packed, job, binary, before)
        require(prefix == record["prefix_sha256"] and record["accepted"] == stopped.LAST
                and not record["completed"], "changed earlier stop")
        return raw
    return c.packet(packed, job, binary, 64, clock, end)


def review(directory, through):
    def read(path):
        return json.loads(path.read_bytes(), object_pairs_hook=c.unique)

    previous = read(BASE/"rows/provenance.json")
    reports = {128: read(BASE/"through-128.json"), 192: read(BASE/"stopped.json")}
    require(reports[128]["passed"] and reports[192]["passed"] is False
            and reports[192]["failed"] == stopped.FAILED
            and reports[192]["prior_sha256"] == sha256((BASE/"through-128.json").read_bytes()).hexdigest()
            and all(a["binary"] == previous["binaries"]["sheet-force"] and a["revision"] == previous["revision"]
                    for a in reports.values()), "original decision")
    meta = read(directory/"provenance.json")
    binary = inventory(meta, (p.name for p in directory.glob("relaxed-*")), through)
    require(binary != reports[128]["binary"], "expected distinct solver release")
    cases, clocks = {}, {}
    for end in ENDS:
        if end > through:
            break
        endpoints = {}
        for clock in c.CLOCKS:
            name = key(clock, end)
            job = meta["runs"][name]
            raw = packet((directory/(name+".txt.gz")).read_bytes(), job, binary, clock, end)
            old = reference(previous, reports, clock, end)
            prefix = None
            if end == 192:
                short = key(clock, 128)
                prior = packet((directory/(short+".txt.gz")).read_bytes(), meta["runs"][short], binary, clock, 128)
                prefix = c.prefix(prior, raw, 64, clock, 128, end)
            result = compare.compare(raw.decode("ascii"), old.decode("ascii"), clock, end)
            require(result["passed"] and result["steps"] == end*clock//192
                    and result["comparison"]["last_step"] == (172 if (clock,end) == (192,192)
                                                               else result["steps"]), name+" comparison")
            cases[name] = dict(result, output_sha256=job["output_sha256"], archived_sha256=job["archived_sha256"],
                               old_sha256=sha256(old).hexdigest(), prefix_sha256=prefix)
            endpoints[clock] = dict(final=dict(a=result["balance"]["final"]["a"]), support16=result["support16"])
        clocks[str(end)] = c.precursor.difference(endpoints[192], endpoints[384])
    return dict(binary=binary, revision=meta["revision"], through=through, cases=cases, clock_changes=clocks,
                passed=True, original_passed=reports[through]["passed"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", type=int, choices=ENDS, required=True)
    args = parser.parse_args()
    print(json.dumps(review(args.rows, args.through), sort_keys=True, indent=2, allow_nan=False))
