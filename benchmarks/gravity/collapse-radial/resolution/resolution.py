#!/usr/bin/env python3
"""Check the radial front at all three times against the primary 2048 history."""
import argparse
import json
from pathlib import Path
import re
import sys
import zlib

BASE = Path(__file__).resolve().parents[1]
if (BASE / "radial.py").exists():
    sys.path[:0] = [str(BASE), str(BASE / "finer")]
import finer
import radial as r
from radial import require

PREVIOUS = "a0e1eb286a079f3e210b9d3e70cf4383e00f11c73a460958b8ec61e1f0bae606"
LIMIT = .005


def names(end):
    require(end in (20, 125), "unregistered radial endpoint")
    return {f"radial-{2*n}-025-{c}-{outer}-{a}-{end}": (2*n, e, c, outer, a, end)
            for n, e, c, outer, a, _ in finer.names(end).values()}


def original():
    raw = (BASE / "finer/through-125.json").read_bytes()
    require(r.digest(raw) == PREVIOUS, "previous release digest")
    previous = json.loads(raw)
    # finer.original replays both original stages and all three negative
    # softening decisions. The new comparison must also reproduce the
    # previous middle-only pass and the 512 byte identities.
    require(previous["passed"] and previous["engineering_passed"]
            and previous == finer.review(BASE / "finer/rows", 125, finer.original()),
            "previous radial release")
    return PREVIOUS


def locations(left, right):
    """Sign follows finer.locations. Distance in faces uses the right spacing."""
    rows = finer.locations(left, right)
    for label, row in rows.items():
        delta = row["signed_change"]
        change = abs(delta)/row["right"] if delta is not None and row["right"] else None
        checks = {}
        for name, shock in (("left", left), ("right", right)):
            frame = shock["frames"][label]
            checks[name+"_detected"] = shock["detected"]
            checks[name+"_supported"] = frame["supported"] and not frame["reasons"]
            checks[name+"_outside_core"] = frame["in_core"] is False
        checks["radius_change"] = change is not None and change < LIMIT
        checks["face_fraction"] = row["face_fraction"] is not None and row["face_fraction"] < LIMIT
        row.update(radius_change=change,
                   signed_fine_faces=delta/right["dr"] if delta is not None else None,
                   checks=checks, missed=[key for key, ok in checks.items() if not ok],
                   passed=all(checks.values()))
    return rows


def decision(pair, left, right):
    rows = locations(left, right)
    missed = [f"{label}.{region}.{field}"
              for label, profile in pair["profiles"].items()
              for region in ("full", "resolved") for field in ("rho", "u", "vr")
              if profile["regions"][region][field] >= .01]
    require(pair["profiles_ok"] == (not missed), "profile decision disagrees with radial reader")
    middle = pair["profiles_ok"] and pair["front_ok"]
    if not pair["front_ok"]:
        missed.append("80.front_ok")
    missed.extend(f"{label}.{key}" for label, row in rows.items() for key in row["missed"])
    return dict(pair, locations=rows, middle_only=middle, missed=missed,
                three_time_front_ok=all(row["passed"] for row in rows.values()),
                three_time=not missed)


def identity(raw, args, job, old):
    n, _, clock, radius, exponent, end = args
    require((n, clock, radius, exponent) == (1024, 1, 2, 6), "wrong identity control")
    key = f"radial-1024-025-1-2-6-{end}"
    prior = old["runs"][key]
    packed = (BASE / "finer/rows" / (key+".txt.gz")).read_bytes()
    require(raw == r.packet(packed, prior, old["binaries"]["collapse-radial"], args)
            and job["output_sha256"] == prior["output_sha256"], "changed primary 1024 record")


def unique(pairs):
    out = dict(pairs)
    require(len(out) == len(pairs), "duplicate archive key")
    return out


def review(directory, end, old_digest):
    require(old_digest == PREVIOUS, "wrong prerequisite digest")
    meta = json.loads((directory / "provenance.json").read_bytes(), object_pairs_hook=unique)
    old = json.loads((BASE / "finer/rows/provenance.json").read_bytes(), object_pairs_hook=unique)
    binary, jobs = meta["binaries"]["collapse-radial"], meta["runs"]
    actual = {k for k, v in jobs.items() if k.startswith("radial-") or "timeout" in v["args"]
              or v["inputs"].get("solver") == binary}
    pilot = names(20)
    require((actual == pilot.keys() | names(125).keys() or (end == 20 and actual == pilot.keys()))
            and {p.name for p in directory.glob("radial-*")} == {k+".txt.gz" for k in actual}
            and len({jobs[k]["name"] for k in actual}) == len(actual)
            and re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "resolution inventory")
    before = None
    if end == 125:
        prior = (directory.parent / "through-20.json").read_bytes()
        before = r.digest(prior)
        require(json.loads(prior, object_pairs_hook=unique) == review(directory, 20, old_digest),
                "resolution pilot replay changed")

    def read(key, args):
        return r.packet((directory / (key+".txt.gz")).read_bytes(), jobs[key], binary, args)

    cases, data = {}, {}
    for key, args in names(end).items():
        raw = read(key, args)
        if args[0] == 1024:
            identity(raw, args, jobs[key], old)
        result, history = r.process(raw, args)
        if end == 125:
            short = key.removesuffix("-125")+"-20"
            result["pilot_prefix_sha256"] = r.prefix(raw, read(short, pilot[short]))
        cases[key] = dict(result, native=jobs[key]["output_sha256"], args=list(args))
        data[key] = args[0], history

    base, primary, *others = cases
    paired = {}
    for kind, left in zip(("grid", "step", "domain", "ambient"), (base, *others)):
        pair = r.compare_cases(left, primary, cases, data, end, "0.025")
        if end == 125:
            pair = decision(pair, cases[left]["shock"], cases[primary]["shock"])
        paired[kind] = pair
    middle = three = None
    missed = []
    if end == 125:
        middle = all(pair["middle_only"] for pair in paired.values())
        three = all(pair["three_time"] for pair in paired.values())
        missed = [kind+"."+item for kind, pair in paired.items() for item in pair["missed"]]
    return dict(binary=binary, revision=meta["revision"], through=end, pilot_sha256=before,
                previous_sha256=old_digest, cases=cases, paired=paired, engineering_passed=True,
                middle_only=middle, three_time=three, missed=missed, passed=end == 20 or three)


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
            AttributeError, IndexError, zlib.error) as error:
        parser.exit(2, f"invalid resolution archive: {error}\n")
