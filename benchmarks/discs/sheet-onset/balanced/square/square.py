#!/usr/bin/env python3
"""Replay full-width shearing squares and compare profiles on common physical bins."""
import argparse
from hashlib import sha256
from itertools import tee, zip_longest
import json
import math
from pathlib import Path
import re
import sys
import zlib

BASE = Path(__file__).resolve().parents[1]
if (BASE/"balanced.py").is_file():
    sys.path.insert(0, str(BASE))
import balanced as b
import ridges

e, d, o, require = b.e, b.e.d, b.e.o, b.require
SIZES, CAPS = (128, 192, 256), (512, 1024)
BASELINE = "abd4652a7b7771a2e78aedf037efa4fde55eb1425f6bdce1b6880cde82544b1d"
RELEASE = "ca7c4f9d2086eb17f2ae765e0d1b8c802a6304a529b2a6904bc19bcbd9653c66"
FIELDS = ("density", "pressure", "u", "v", "w")
FIRST_LAUNCH = "2746ca9b1c84127eeec9a6fea09163ad6d643ca58f5d762455fe4705a403cb79"
# Two workflows never started and were submitted again under new names.
RESUBMISSION = "2ebe16ced929f934fa62d36f796b27d43846d598f91bd020e62dd0114e3e27b6"
AGAIN = {"g2-axis-512-6-256": "sqf29r6", "g53-axis-512-6-256": "sqf29r6"}


def label(gas, cap, end, n):
    require(gas in d.fixed.GAMMA and cap in CAPS and n in SIZES and end in o.ENDS, "square case")
    return f"{gas}-axis-{cap}-{end}-{n}"


def inventory(through):
    require(through in o.ENDS, "release")
    return {label(g, c, t, n): (g, c, t, n) for t in o.ENDS if t <= through
            for g in d.fixed.GAMMA for c in CAPS for n in SIZES}


def command(gas, cap, end, n):
    label(gas, cap, end, n)
    return ["timeout", "28800", "./solver", "square", gas, "axis", str(cap), str(end), str(n)]


def packet(directory, job, binary, gas, cap, end, n):
    key = label(gas, cap, end, n)
    group = AGAIN.get(key, f"sqf27r{end}")
    require(job["group"] == group and job["name"] == f"om26-{group}-{key}.1"
            and all(type(job[k]) is int for k in ("return_code", "cpu", "threads", "trailing_lfs_removed")),
            "square identity or resources")
    stream = d.capture(directory, key, job, binary, command(gas, cap, end, n), "4Gi")
    require(next(stream, "") == f"SHEET_SQUARE_V1 {gas} axis {cap} {end} {n} {n} {binary}\n",
            "square shape or executable")
    yield e.header(gas, "axis", cap, end, binary)
    for line in stream:
        if line.startswith("COMPLETE "):
            line += "\n"*job["trailing_lfs_removed"]
            require(re.fullmatch(r"COMPLETE [0-9a-f]{64}\n", line), "native completion")
        require(line.endswith("\n") and "\r" not in line, "native line ending")
        yield line


def baseline():
    raw = (BASE/"rows/provenance.json").read_bytes()
    report = (BASE/"through-18.json").read_bytes()
    require(sha256(raw).hexdigest() == BASELINE and sha256(report).hexdigest() == RELEASE,
            "changed square baseline")
    meta = json.loads(raw, object_pairs_hook=e.unique)
    saved = json.loads(report, object_pairs_hook=e.unique)
    require(saved["manifest_sha256"] == BASELINE and saved["passed"] is True
            and saved["binary"] == e.build(meta), "failed or unbound baseline")
    return meta


def resubmitted(launch):
    """Return the original submissions with the two registered replacement names."""
    raw = (BASE/"square"/"resubmission-6.json").read_bytes()
    require(sha256(raw).hexdigest() == RESUBMISSION, "changed resubmission")
    record = json.loads(raw, object_pairs_hook=e.unique)
    require(record["launch_sha256"] == FIRST_LAUNCH and record["runs"].keys() == AGAIN.keys(),
            "resubmission inventory")
    runs = dict(launch["runs"])
    for key, new in record["runs"].items():
        old = runs[key]
        require(new["replaces"] == old["name"] and new["solver_sha256"] == old["inputs"]["solver"]
                and all(new[k] == old[k] for k in ("args", "command_sha256", "image_sha256",
                                                   "cpu", "threads", "memory")), key+" resubmission")
        runs[key] = dict(old, name=new["name"])
    return dict(launch, runs=runs)


def bind(meta, launch, end):
    """Match original submission metadata before opening any output."""
    jobs = {k for k, args in inventory(end).items() if args[2] == end}
    require(launch["runs"].keys() == jobs and launch["binary"] == e.build(meta)
            and launch["revision"] == meta["revision"] and launch["prior"] == BASELINE
            and launch["report"] == RELEASE, "submission build or inventory")
    for key, original in launch["runs"].items():
        job = meta["runs"][key]
        fields = {"name", "args", "threads", "cpu", "inputs", "memory", "command_sha256", "image_sha256"}
        require(original.keys() == fields | {"created_utc"}
                and all(job[k] == original[k] for k in fields)
                and job["resources"][:2] == ["x86_64", "1"]
                and job["resources"][-1] == "4294967296", key+" submission or observed resources")


def build_record(witness, line, count):
    """Check each executable's final link at 6, 12 or 18. Keep all other records verbatim."""
    require(not witness.complete, "data after completion")
    if line.startswith("COMPLETE "):
        require(len(witness.checkpoints) == len(set(witness.checkpoints)) == count
                and line == f"COMPLETE {witness.checkpoints[-1]}\n", "completion or checkpoint count")
        witness.complete = True
        return "COMPLETE\n"
    return witness.physical(line)


def identical(current, old, header, prior, *, end=None, report=None):
    require(next(current, "") == header and next(old, "") == prior, "comparison header")
    require((end is None and report is None) or (end in o.ENDS and report == {}), "comparison settings")
    new, archived = b.s.Witness(), b.s.Witness()
    changed = dict(TRY=0, CHECKPOINT=0, COMPLETE=0)
    first = None
    yield header
    for i, (a, v) in enumerate(zip_longest(current, old)):
        require(a is not None and v is not None, "different stream lengths")
        if report is None:
            require(a == v, f"changed 128-square record {i+2}")
        else:
            require(build_record(new, a, end//6) == build_record(archived, v, end//6),
                    f"changed 128-square physical record {i+2}")
            if a != v:
                marker = a.split()[0]
                require(marker in changed, "unexpected build-specific field")
                changed[marker] += 1
                if first is None:
                    first = dict(line=i+2, marker=marker)
        yield a
    if report is not None:
        require(new.complete and archived.complete, "missing build completion")
        report.update(literal_records_equal=first is None, physical_records_equal=True,
                      first_difference=first, differing_digests=changed,
                      current_checkpoints=new.checkpoints, archived_checkpoints=archived.checkpoints)


def profile(cells, gamma, n):
    require(n in SIZES, "profile grid")
    columns = ridges.columns(cells, gamma, n)
    rho = [r["density"] for r in columns]
    total, h, stride = math.fsum(rho), o.L/n, n//64
    metrics = dict(peak=max(rho), trough=min(rho))
    for k, level in (("half_peak", max(rho)/2), ("half_contrast", (max(rho)+min(rho))/2)):
        width = ridges.widths(rho, level)["primary_cells"]
        metrics[k+"_cells"] = width
        metrics[k+"_width"] = h*width if width is not None else None
    wrapped = rho+rho
    for multiple, denom in ((1, 8), (2, 4), (4, 2)):
        count = multiple*stride
        metrics[f"fraction_1_{denom}"] = max(math.fsum(wrapped[i:i+count]) for i in range(n))/total
    bins = {k: [] for k in FIELDS}
    for i in range(0, n, stride):
        group = columns[i:i+stride]
        mass = math.fsum(r["density"] for r in group)
        for k in ("density", "pressure"):
            bins[k].append(math.fsum(r[k] for r in group)/stride)
        for k in ("u", "v", "w"):
            bins[k].append(math.fsum(r[k]*r["density"] for r in group)/mass)
    return dict(metrics=metrics, profiles=bins)


def compare(new, old):
    differences = {}
    for k in FIELDS:
        a, b0 = new["profiles"][k], old["profiles"][k]
        require(len(a) == len(b0) == 64, "common bin count")
        delta = [abs(x-y) for x, y in zip(a, b0)]
        differences[k] = dict(mean=math.fsum(delta)/64, maximum=max(delta))
    return dict(signed=ridges.difference(new["metrics"], old["metrics"]), absolute=differences)


def compare_clocks(a, b0):
    """Durations with identical accepted dt on the two dyadic time partitions."""
    require(a[0] == b0[0] == 0 and a[-1] == b0[-1] > 0, "clock coverage")
    i = j = same = t = 0
    while t < a[-1]:
        right = min(a[i+1], b0[j+1])
        require(right > t, "clock order")
        if a[i+1]-a[i] == b0[j+1]-b0[j]:
            same += right-t
        i += a[i+1] == right
        j += b0[j+1] == right
        t = right
    require(i+1 == len(a) and j+1 == len(b0), "trailing clock")
    return dict(same_dt_duration=same, identical=a == b0)


def replay(directory, jobs, binary, old, gas, cap, end, n):
    def get(t):
        return packet(directory, jobs[label(gas, cap, t, n)], binary, gas, cap, t, n)

    gamma = d.fixed.GAMMA[gas]
    current, previous = get(end), None
    reference = n == 128 and cap == 512
    comparison = {} if reference else None
    if reference:
        prior = e.build(old)
        archived = b.packet(BASE/"rows", old["runs"][f"{gas}-axis-{cap}-{end}"],
                            prior, gas, "axis", cap, end)
        current = identical(current, archived, e.header(gas, "axis", cap, end, binary),
                            e.header(gas, "axis", cap, end, prior), end=end, report=comparison)
    if end > 6:
        shorter, filtered = tee(get(end-6))
        current = e.prefix(current, shorter, gas, "axis", cap, end, binary)
        previous = e.c.History(gamma).strip(b.Ledger(end-6, n=n).strip(filtered))
    history, ledger = e.c.History(gamma), b.Ledger(end, n=n)
    frames = {}

    def record(t, cells):
        frames[str(t)] = profile(cells, gamma, n)

    legacy = d.read(history.strip(ledger.strip(current)), gas, "axis", cap, end, binary,
                    [], previous, trace=True, square=n, on_frame=record)
    case = e.measure(history, legacy, end)
    lab = math.fsum(row[4] for row in o.seed(n, gamma, "axis"))/b.s.AREA
    case.update(physical_identity_through=end if reference else 0, frames=frames, cross_build=comparison,
                stage_work=ledger.measure(history, case, lab),
                max_transverse_rms=math.sqrt(max(r["variance_y"] for r in history.fine)))
    return case, [row["t"] for row in history.steps]


def review(directory, through):
    old = baseline()
    source = (directory/"provenance.json").read_bytes()
    meta = json.loads(source, object_pairs_hook=e.unique)
    binary, jobs = e.build(meta), meta["runs"]
    selected = inventory(through)
    require(selected.keys() == jobs.keys() == {p.name[:-7] for p in directory.glob("*.txt.gz")}
            and meta["binaries"] == {"sheet-onset": binary}, "square inventory")
    for end in o.ENDS:
        if end <= through:
            raw = (BASE/"square"/f"launch-{end}.json").read_bytes()
            require(end != 6 or sha256(raw).hexdigest() == FIRST_LAUNCH, "changed first launch")
            launch = json.loads(raw, object_pairs_hook=e.unique)
            bind(meta, resubmitted(launch) if end == 6 else launch, end)
    cases, clocks, changes = {}, {}, {}
    for key, (gas, cap, end, n) in selected.items():
        case, epochs = replay(directory, jobs, binary, old, gas, cap, end, n)
        cases[key], clocks[key] = case, epochs
        if n > 128:
            low = label(gas, cap, end, n-64)
            changes[key+"-grid"] = compare(case["frames"][str(end)], cases[low]["frames"][str(end)])
        if cap == 1024:
            low = label(gas, 512, end, n)
            changes[key+"-clock"] = dict(**compare(case["frames"][str(end)], cases[low]["frames"][str(end)]),
                                          **compare_clocks(epochs, clocks[low]))
    failed = sorted(k+"/"+span for k, case in cases.items() for span, w in case["windows"].items()
                    if not w["passed"])
    return dict(through=through, binary=binary, revision=meta["revision"],
                manifest_sha256=sha256(source).hexdigest(), baseline=BASELINE,
                cases=cases, differences=changes, failed_windows=failed,
                failed_windows_16=e.coarse_failures(cases), passed=not failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, choices=o.ENDS, type=int)
    args = parser.parse_args()
    try:
        result = review(args.rows, args.through)
        print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid square history: {exc}\n")
    sys.exit(0 if result["passed"] else 1)
