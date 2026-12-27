#!/usr/bin/env python3
"""Verify staged material trajectories and reduce profiles through one release."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import zlib


HERE = Path(__file__).resolve().parent
if (HERE.parent/"material.py").is_file():
    sys.path[:0] = [str(HERE.parent), str(HERE.parent/"precursor"), str(HERE.parent/"collision")]
import material as m
from material import require
import precursor
import profiles
import stream


ENDS = (98, 128, 192)
CLOCKS = (192, 384)
BASE = HERE.parent/"precursor"/"rows"
MANIFEST = "220b6032a7ae602deb84418342ce62d9009a936478515fb29b5273b8be471d31"


def key(n, clock, end):
    return f"stream-{n}-{clock}-{end}"


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate manifest key")
    return data


def inventory(meta, archives, through):
    """Later releases may be present as whole groups. Score only the requested ones."""
    require(through in ENDS, "unknown endpoint")
    binary, jobs = meta["binaries"]["sheet-force"], meta["runs"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off"
            and meta["codegen_units"] == 16, "build identity")
    names = {k for k, job in jobs.items() if k.startswith("stream-") or "stream" in job["args"]}
    groups = [{key(n, clock, end) for n in m.SIDES for clock in CLOCKS for end in ENDS if end <= stop}
              for stop in ENDS if stop >= through]
    require(names in groups and set(archives) == {k+".txt.gz" for k in names}, "stream inventory")
    return binary


def packet(packed, job, binary, n, clock, end):
    require(n in m.SIDES and clock in CLOCKS and end in ENDS, "unregistered stream")
    name = key(n, clock, end)
    args = ["timeout", "1800", "./solver", "stream", str(n), str(clock), str(end)]
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == args and job["inputs"] == {"solver": binary}
            and type(job["return_code"]) is int and job["return_code"] == 0
            and type(job["cpu"]) is int and type(job["threads"]) is int
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["compression"] == "gzip" and type(lfs) is int and lfs in (0, 1),
            "receipt "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "observed resources "+name)
    require(sha256(packed).hexdigest() == job["archived_sha256"], "archive digest "+name)
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"], "stdout digest "+name)
    return raw


def split(raw, n, clock, end, tag=b"STREAM_V1"):
    count = end*clock//192
    head, sep, body = raw.partition(b"\n")
    start = tag+f" {n} {clock} {count} ".encode()
    trailer = f"END {count}\n".encode()
    require(sep and head.startswith(start) and body.endswith(b"\n"+trailer)
            and b"\r" not in raw, "trajectory framing")
    return head[len(start):], body[:-len(trailer)]


def opening(reference, raw, n, clock, end):
    """Match the model and all initial labels, gas loads and point fields bytewise."""
    model, base = split(reference, n, clock, 98, b"MATERIAL_V1")
    current, body = split(raw, n, clock, end)
    before, sep, _ = base.partition(b"\nSTEP 1 ")
    initial, marker, _ = body.partition(b"\nSTEP 1 ")
    require(model == current and sep and marker and before and initial == before,
            "changed precursor initialization")
    return sha256(initial+b"\n").hexdigest()


def prefix(short, long, n, clock, earlier, later):
    model, first = split(short, n, clock, earlier)
    current, following = split(long, n, clock, later)
    next_step = f"STEP {earlier*clock//192+1} ".encode()
    require(earlier < later and model == current and following.startswith(first+next_step),
            "changed stream prefix")
    return sha256(first).hexdigest()


def case(raw, n, clock, end):
    steps = end*clock//192
    summary, states = stream.read(raw.decode("ascii"), n, clock, end)
    require((summary["n"], summary["clock"], summary["end"], summary["steps"]) == (n, clock, end, steps)
            and summary["boundaries"] == len(states) == steps+1 and summary["passed"] is True,
            "balance "+key(n, clock, end))
    last = states[-1]
    m.check((last.a,), (m.A0*2.5**(end/192),), "final epoch")
    endpoint = dict(final=dict(a=last.a), support16=precursor.support(last.gas))
    profile = profiles.measure(states, n, clock, end)
    return dict(n=n, clock=clock, end=end, steps=steps, balance=summary, profiles=profile), endpoint


def review(directory, through):
    original = (BASE/"provenance.json").read_bytes()
    require(sha256(original).hexdigest() == MANIFEST, "changed precursor manifest")
    baseline = json.loads(original, object_pairs_hook=unique)
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = inventory(meta, (p.name for p in directory.glob("stream-*")), through)
    cases, endpoints, grid, time = {}, {}, {}, {}
    for n in m.SIDES:
        for clock in CLOCKS:
            source = precursor.key(n, clock, 98)
            ref = baseline["runs"][source]
            old = precursor.packet((BASE/(source+".txt.gz")).read_bytes(), ref,
                                   baseline["binaries"]["sheet-force"], n, clock, 98)
            previous = None
            for end in ENDS:
                if end > through:
                    break
                name = key(n, clock, end)
                job = meta["runs"][name]
                raw = packet((directory/(name+".txt.gz")).read_bytes(), job, binary, n, clock, end)
                receipt = dict(archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"],
                               precursor_sha256=ref["output_sha256"],
                               initial_sha256=opening(old, raw, n, clock, end))
                if previous is not None:
                    earlier, short = previous
                    receipt.update(prefix_through=earlier,
                                   prefix_sha256=prefix(short, raw, n, clock, earlier, end))
                previous = end, raw
                result, endpoint = case(raw, n, clock, end)
                cases[name] = dict(result, **receipt)
                endpoints[name] = endpoint
                if n != m.SIDES[0]:
                    grid[name] = precursor.difference(endpoints[key(n//2, clock, end)], endpoint)
                if clock != CLOCKS[0]:
                    time[name] = precursor.difference(endpoints[key(n, clock//2, end)], endpoint)
    return dict(through=through, binary=binary, revision=meta["revision"], precursor_manifest=MANIFEST,
                cases=cases, grid_changes=grid, clock_changes=time, passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=ENDS, type=int, required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows, args.through), indent=2, sort_keys=True, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error) as exc:
        parser.exit(1, f"invalid stream archive: {exc}\n")


if __name__ == "__main__":
    sys.exit(main())
