#!/usr/bin/env python3
"""Compare six-unit trace trajectories with the failed dyadic sheet experiment."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys


BASE = Path(__file__).resolve().parents[1] / "dyadic"
if (BASE / "dyadic.py").is_file():
    sys.path.insert(0, str(BASE))
import dyadic as d


require = d.require
DECISION = "abb99f6d4af1cdf265965716b1504f0b2e1d1ffe01cb989ee954b14b5635c236"
MANIFEST = "c114cc73d86f685f8f73840ebe2e745d1a64a2103dd1e0971d1a084725266be0"
CASES = {f"{name}-{mode}-{cap}-6": (name, mode, cap)
         for name in d.fixed.GAMMA for mode in d.o.MODES for cap in d.CAPS}
CONTROLS = {"control-"+k for k in CASES if k.endswith("-lead-256-6")}
SPANS = {f"{i}-{i+1}" for i in range(6)} | {"0-6"}


def inventory(jobs, archives):
    expected = CASES.keys() | CONTROLS
    physical = {k for k, job in jobs.items() if k.startswith(("g2-", "g53-", "control-"))
                or job["args"][2:4] in (["./solver", "trace"], ["./solver", "dyadic"])}
    require(physical == expected and set(archives) == expected, "trace or control inventory")


def failures(cases):
    require(cases.keys() == CASES.keys(), "trajectory inventory")
    failed = []
    for key, case in cases.items():
        windows = case["windows"]
        require(windows.keys() == SPANS and case["passed"] is all(w["passed"] for w in windows.values()),
                key+" window inventory or verdict")
        failed.extend(key+"/"+span for span, w in windows.items() if not w["passed"])
    return sorted(failed)


def baseline(prior, replay):
    require(prior["through"] == replay["through"] == 6 and prior["binary"] == replay["binary"]
            and prior["revision"] == replay["revision"] and all(
                r["passed"] is False and r["numerical"] is False and r["transport"] is None
                for r in (prior, replay)), "changed dyadic decision")
    failed = failures(prior["cases"])
    require(len(failed) == 16 and failed == failures(replay["cases"]), "changed failed windows")
    for key in CASES:
        require(prior["cases"][key]["windows"] == replay["cases"][key]["windows"],
                key+" changed dyadic measurements")
    return dict(decision_sha256=DECISION, manifest_sha256=MANIFEST, binary=prior["binary"],
                revision=prior["revision"], passed=False, failed_windows=failed)


def physical(line):
    """Mask build-dependent digests only. Both streams are validated by the dyadic reader."""
    if line.startswith(("SHEET_DYADIC_V1 ", "SHEET_TRACE_V1 ")):
        line = "HEADER "+line.split(" ", 1)[1]
    if line.startswith(("HEADER ", "CHECKPOINT ", "COMPLETE ")):
        return re.sub(r" [0-9a-f]{64}$", " <digest>", line)
    if line.startswith("TRY "):
        return re.sub(r" ([0-9a-f]{64}) \1$", " <digest> <digest>", line)
    return line


def matched(current, old, full):
    """Compare through the initial ROW or through EOF, consuming both receipt checks."""
    for i, line in enumerate(current):
        if full or i < 3:
            before = next(old, None)
            require(before is not None and physical(line) == physical(before),
                    f"physical history changed at line {i+1}")
        yield line
    if full:
        require(next(old, None) is None, "shorter physical history")
    else:
        for _ in old:
            pass


def changes(old, new):
    require(old.keys() == new.keys(), "unmatched windows")

    def values(w):
        fields = ("blend_over_cooling", "residual_over_cooling", "q", "gravity",
                  "alpha", "weighted", "transport")
        return dict(pressure_error=w["cooling_law"]/w["cooling"]-1, **{k: w[k] for k in fields})

    result = {}
    for span, window in new.items():
        prior = values(old[span])
        result[span] = {k: x-prior[k] for k, x in values(window).items()}
    return result


def review(directory):
    source = (BASE / "through-6.json").read_bytes()
    receipts = (BASE / "rows" / "provenance.json").read_bytes()
    require(sha256(source).hexdigest() == DECISION and sha256(receipts).hexdigest() == MANIFEST,
            "changed dyadic archive")
    prior = json.loads(source)
    history = baseline(prior, d.review(BASE / "rows", 6))
    original = json.loads(receipts)["runs"]
    meta = json.loads((directory / "provenance.json").read_bytes())
    binary, jobs = meta["binaries"]["sheet-onset"], meta["runs"]
    require(d.HASH.fullmatch(binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]), "build")
    inventory(jobs, (path.name[:-7] for path in directory.glob("*.txt.gz")))
    fixed = d.references()
    cases, controls, delta = {}, {}, {}
    for key in sorted(CONTROLS)+list(CASES):
        control = key in CONTROLS
        base = key.removeprefix("control-")
        name, mode, cap = CASES[base]
        reference = fixed[f"{name}-{mode}"]
        old = d.packet(BASE / "rows", original[base], history["binary"], name, mode, cap, 6)
        new = d.packet(directory, jobs[key], binary, name, mode, cap, 6,
                       trace=not control, prefix="control-" if control else "")
        full = control or mode == "axis"
        case = d.read(matched(new, old, full), name, mode, cap, 6, binary,
                      reference if control else reference[:1], trace=not control)
        previous = prior["cases"][base]["windows"]
        if full:
            require(case["windows"] == previous, key+" changed control windows")
        if control:
            controls[key] = dict(physical_identity=True, original_passed=case["passed"],
                                 steps=case["steps"], checkpoints=case["checkpoints"])
        else:
            case["physical_identity_through"] = 6 if full else 0
            cases[key] = case
            delta[key] = changes(previous, case["windows"])
    clocks = {f"{name}-{mode}-6": d.difference(
        *(cases[f"{name}-{mode}-{cap}-6"]["windows"] for cap in d.CAPS))
        for name in d.fixed.GAMMA for mode in d.o.MODES}
    failed = failures(cases)
    return dict(through=6, binary=binary, revision=meta["revision"], baseline=history,
                cases=cases, controls=controls, signed_changes=delta, absolute_cap_changes=clocks,
                failed_windows=failed, numerical=not failed, transport=None, passed=not failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    result = review(parser.parse_args().rows)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if result["passed"] else 1)
