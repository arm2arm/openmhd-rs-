#!/usr/bin/env python3
"""Replay the three trace-sensor onset endpoints and the matched transport screens."""
import argparse
from hashlib import sha256
from itertools import tee
import json
from pathlib import Path
import re
import sys
import zlib

BASE = Path(__file__).resolve().parents[1] / "cadence"
if (BASE / "cadence.py").is_file():
    sys.path.insert(0, str(BASE))
import cadence as c

d, o, trace, require = c.d, c.o, c.trace, c.require
DECISION = "d9043279b06117327e3e2c8be593e59e1efcef46eb84561e0605f1409cec4b04"
MANIFEST = "ccd1ad3f5c459c5ab9bf15889134dffffe3af3d959218f13d74ccec7fb49e656"
RATES = ("32", "64")


def unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "duplicate receipt key")
    return row


def build(meta):
    binary = meta["binaries"]["sheet-onset"]
    require(d.HASH.fullmatch(binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off"
            and meta["codegen_units"] == 16, "build identity")
    return binary


def baseline():
    decision = (BASE/"results.json").read_bytes()
    receipts = (BASE/"rows"/"provenance.json").read_bytes()
    require(sha256(decision).hexdigest() == DECISION and sha256(receipts).hexdigest() == MANIFEST,
            "changed six-unit decision or manifest")
    old = json.loads(decision, object_pairs_hook=unique)
    meta = json.loads(receipts, object_pairs_hook=unique)
    binary = build(meta)
    replay = c.review(BASE/"rows")
    for data in (old, replay):
        require(data["through"] == 6 and data["passed"] is True and data["numerical"] is True
                and data["transport"] is None and data["failed_windows"] == []
                and trace.failures(data["cases"]) == [] and data["binary"] == binary
                and data["revision"] == meta["revision"] and data["baseline"]["passed"] is False
                and data["baseline"]["failed_windows"] == c.FAILED, "invalid cadence decision")
        require(coarse_failures(data["cases"]) == c.FAILED, "lost original pressure failures")
    for key, case in old["cases"].items():
        require(case["windows"] == replay["cases"][key]["windows"], key+" cadence windows")
    return old, meta["runs"]


def inventory(through):
    require(through in o.ENDS, "endpoint")
    return {f"{name}-{mode}-{cap}-{stop}": (name, mode, cap, stop)
            for stop in o.ENDS if stop <= through
            for name in d.fixed.GAMMA for mode in o.MODES for cap in d.CAPS}


def check_inventory(jobs, archives, through):
    selected = inventory(through)
    physical = {key for key, job in jobs.items() if key.startswith(("g2-", "g53-", "control-"))
                or job["args"][2:4] == ["./solver", "cadence"]}
    # Earlier decisions remain reproducible as later archives arrive.
    require(selected.keys() <= physical == set(archives) <= inventory(18).keys(),
            "incomplete or unexpected onset inventory")
    return selected


def packet(directory, job, binary, name, mode, cap, stop):
    args = ["timeout", "5400", "./solver", "cadence", name, mode, str(cap), str(stop)]
    require(job["args"] == args, "extended cadence command")
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "observed resources")
    # d.packet verifies both hashes, compression, return code, executable and resources.
    args[3] = "trace"
    return d.packet(directory, dict(job, args=args), binary, name, mode, cap, stop, trace=True)


def header(name, mode, cap, stop, binary):
    return f"SHEET_CADENCE_V1 {name} {mode} {cap} {stop} {binary}\n"


def physical(current, old, name, mode, cap, binary, prior):
    """Keep THERM and FINE in the cross-build comparison. Verify each header first."""
    first = next(current, "")
    require(first == header(name, mode, cap, 6, binary)
            and next(old, "") == header(name, mode, cap, 6, prior), "six-unit header")
    yield first
    yield from trace.matched(current, old, full=True)


def prefix(current, previous, name, mode, cap, stop, binary):
    """Match all raw records from COLUMNS through the preceding checkpoint, inclusive."""
    first = next(current, "")
    require(stop in (12, 18) and first == header(name, mode, cap, stop, binary)
            and next(previous, "") == header(name, mode, cap, stop-6, binary), "prefix header")
    yield first
    remaining = stop//6-1
    for i, line in enumerate(current):
        require(line == next(previous, None), f"changed raw prefix at line {i+2}")
        if line.startswith("CHECKPOINT "):
            remaining -= 1
            if remaining == 0:
                match = re.fullmatch(r"CHECKPOINT ([0-9a-f]{64})\n", line)
                require(match, "checkpoint record")
                d.finish(previous, match[1])
                yield line
                yield from current
                return
        yield line
    raise ValueError("truncated raw prefix")


def spans(end):
    return ({f"{i}-{i+1}" for i in range(end)}
            | {f"{i-6}-{i}" for i in range(6, end+1, 6)}
            | {f"0-{i}" for i in range(6, end+1, 6)})


def measure(history, legacy, stop):
    require(len(history.steps) == legacy["steps"]+1 and len(history.fine) == 64*stop+1
            and legacy["samples"] == 16*stop+1 and legacy["windows"].keys() == spans(stop)
            and legacy["checkpoints"].keys() == set(range(6, stop+1, 6))
            and legacy["reconstruction_max"].keys() == set(range(0, stop+1, 6)), "sample inventory")
    windows = c.measure(history, legacy.pop("windows"))
    return dict(passed=all(w["passed"] for w in windows.values()), windows=windows,
                legacy=legacy, physical_identity_through=6, **history.diagnostics())


def coarse_failures(cases):
    return sorted(key+"/"+span for key, case in cases.items() for span, w in case["windows"].items()
                  if not w["samples"]["16"]["passed"])


def transport(cases, through):
    screens = {}
    for key, (name, mode, cap, stop) in inventory(through).items():
        if stop == 6 or mode == "axis":
            continue
        axis = f"{name}-axis-{cap}-{stop}"
        span = f"{stop-6}-{stop}"
        wave = cases[key]["windows"][span]["samples"]
        control = cases[axis]["windows"][span]["samples"]
        for rate in RATES:
            for row in (wave[rate], control[rate]):
                require((row["start"], row["end"]) == (stop-6, stop), "transport epoch")
            screens[f"{key}/{span}/{rate}"] = dict(axis=axis, **o.screen(wave[rate], control[rate]))
    verdict = all(s["passed"] for s in screens.values()) if through == 18 else None
    return screens, verdict


def cap_differences(cases, through):
    changes = {}
    for key, (name, mode, cap, stop) in inventory(through).items():
        if cap == d.CAPS[0]:
            other = f"{name}-{mode}-{d.CAPS[1]}-{stop}"
            for rate in RATES:
                pair = [{k: w["samples"][rate] for k, w in cases[j]["windows"].items()}
                        for j in (key, other)]
                changes[f"{name}-{mode}-{stop}/{rate}"] = d.difference(*pair)
    return changes


def review(directory, through):
    original, old_jobs = baseline()
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary, jobs = build(meta), meta["runs"]
    selected = check_inventory(jobs, (p.name[:-7] for p in directory.glob("*.txt.gz")), through)
    fixed, cases = d.references(), {}
    for key, (name, mode, cap, stop) in selected.items():
        initial = fixed[f"{name}-{mode}"][:1]
        history = c.History(d.fixed.GAMMA[name])
        current = packet(directory, jobs[key], binary, name, mode, cap, stop)
        previous = None
        if stop == 6:
            archived = packet(BASE/"rows", old_jobs[key], original["binary"], name, mode, cap, 6)
            raw = physical(current, archived, name, mode, cap, binary, original["binary"])
            prior = original["cases"][key]
        else:
            prior_key = f"{name}-{mode}-{cap}-{stop-6}"
            prior = cases[prior_key]
            # The two consumers advance together. Compare raw rows and let
            # the original dyadic reader check checkpoint boundaries too.
            raw_old, filtered = tee(packet(directory, jobs[prior_key], binary, name, mode, cap, stop-6))
            raw = prefix(current, raw_old, name, mode, cap, stop, binary)
            previous = c.History(history.gamma).strip(filtered)
        legacy = d.read(history.strip(raw), name, mode, cap, stop, binary, initial, previous, trace=True)
        case = measure(history, legacy, stop)
        require(all(case["windows"][k] == w for k, w in prior["windows"].items()),
                key+" earlier measurements changed")
        cases[key] = case
    failed = sorted(key+"/"+span for key, case in cases.items() for span, w in case["windows"].items()
                    if not w["passed"])
    screens, score = transport(cases, through)
    return dict(through=through, binary=binary, revision=meta["revision"],
                baseline=dict(decision_sha256=DECISION, manifest_sha256=MANIFEST,
                              binary=original["binary"], revision=original["revision"],
                              passed=True, trace=original["baseline"]),
                cases=cases, failed_windows=failed, failed_windows_16=coarse_failures(cases),
                absolute_cap_changes=cap_differences(cases, through), screens=screens,
                numerical=not failed, transport=score, passed=not failed and score is not False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, choices=o.ENDS, type=int)
    args = parser.parse_args()
    try:
        result = review(args.rows, args.through)
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid onset extension: {exc}\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
