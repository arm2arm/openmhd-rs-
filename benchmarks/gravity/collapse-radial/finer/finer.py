#!/usr/bin/env python3
"""Replay one registered grid doubling without changing the shock locator."""
import argparse
import json
from pathlib import Path
import re
import sys
import zlib

BASE = Path(__file__).resolve().parents[1]
if (BASE/"radial.py").exists():
    sys.path.insert(0, str(BASE))
import radial as r
from radial import require


def names(end):
    return {f"radial-{n}-025-{c}-{outer}-{a}-{end}": (n, "0.025", c, outer, a, end)
            for n, c, outer, a in [(512, 1, 2, 6), *((1024, *x[1:]) for x in r.MATRIX[2:])]}


def locations(left, right):
    rows = {}
    for label in ("75", "80", "85"):
        a, b = [v["frames"][label]["radius"] for v in (left, right)]
        rows[label] = dict(left=a, right=b, signed_change=b-a if None not in (a, b) else None,
                           face_fraction=right["dr"]/b if b else None)
    return rows


def original():
    body = (BASE/"through-125.json").read_bytes()
    record = json.loads(body)
    require(not record["passed"] and record["engineering_passed"]
            and record["usable"] == dict.fromkeys(r.EPS, False)
            and record == r.review(BASE/"rows", 125), "previous ladder")
    return r.digest(body)


def identity(raw, args, old):
    name = next(iter(names(args[-1])))
    key = old["runs"][name]
    binary = old["binaries"]["collapse-radial"]
    packed = (BASE/"rows"/(name+".txt.gz")).read_bytes()
    require(raw == r.packet(packed, key, binary, args), "changed primary 512 record")


def review(directory, end, old_digest):
    meta = json.loads((directory/"provenance.json").read_bytes())
    old = json.loads((BASE/"rows/provenance.json").read_bytes())
    binary, jobs = meta["binaries"]["collapse-radial"], meta["runs"]
    actual = {k for k, v in jobs.items() if "timeout" in v["args"] or k.startswith("radial-")}
    earlier = names(20)
    require((actual == earlier.keys() | names(125).keys() or (end == 20 and actual == earlier.keys()))
            and {p.name for p in directory.glob("radial-*")} == {k+".txt.gz" for k in actual}
            and re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "finer inventory")
    before = None
    if end == 125:
        prior = (directory.parent/"through-20.json").read_bytes()
        before = r.digest(prior)
        require(json.loads(prior) == review(directory, 20, old_digest), "finer pilot replay changed")

    def read(key, args):
        return r.packet((directory/(key+".txt.gz")).read_bytes(), jobs[key], binary, args)

    cases, data = {}, {}
    for key, args in names(end).items():
        raw = read(key, args)
        if args[0] == 512:
            identity(raw, args, old)
        result, history = r.process(raw, args)
        if end == 125:
            short = key.removesuffix("-125")+"-20"
            result["pilot_prefix_sha256"] = r.prefix(raw, read(short, earlier[short]))
        cases[key] = dict(result, native=jobs[key]["output_sha256"], args=list(args))
        data[key] = args[0], history
    base, primary, *others = cases
    paired = {}
    for kind, left in zip(("grid", "step", "domain", "ambient"), (base, *others)):
        pair = r.compare_cases(left, primary, cases, data, end, "0.025")
        if end == 125:
            pair["locations"] = locations(cases[left]["shock"], cases[primary]["shock"])
        paired[kind] = pair
    passed = end == 20 or all(q["profiles_ok"] and q["front_ok"] for q in paired.values())
    return dict(binary=binary, revision=meta["revision"], through=end, pilot_sha256=before,
                previous_sha256=old_digest, cases=cases, paired=paired, engineering_passed=True,
                passed=passed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", type=int, choices=[20, 125], required=True)
    opt = parser.parse_args()
    try:
        report = review(opt.rows, opt.through, original())
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
        sys.exit(0 if report["passed"] else 1)
    except (OSError, EOFError, ArithmeticError, ValueError, StopIteration, KeyError, TypeError,
            IndexError, zlib.error) as error:
        parser.exit(2, f"invalid finer archive: {error}\n")
