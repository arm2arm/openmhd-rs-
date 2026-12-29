#!/usr/bin/env python3
"""Replay the expanding sheet with the common-strain pressure and compare it with both references."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import zlib

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
if (BASE/"paired/paired.py").is_file():
    sys.path.insert(0, str(BASE/"paired"))
import paired
from paired import m, r, replay, require, widths

c, stream, precursor = r.c, r.stream, r.precursor
TAG, GROUP = b"STRAIN_V1", "sst29r"
ENDS = (98, 128, 192)
STREAMS = "c3d4f62df79fb93d4ed79202dcedde49f5f07251b54dbe7a3a32847eddc9783a"
BUILD = ("binaries", "build_job", "codegen_units", "lto", "profile", "revision", "rustc", "source_tgz_sha256")
# Commands that share the changed code must reproduce their archived output.
OLD = {
    "old-stream": ("stream 32 384 98", BASE/"rows", "stream-32-384-98"),
    "old-relaxed": ("relaxed 64 384 128", BASE/"relaxed/rows", "relaxed-64-384-128"),
    "old-smooth": ("refine smooth 128 384 98", BASE/"refine/rows", "refine-smooth-128-384-98"),
    "old-paired": ("paired 128 384 98", BASE/"paired/rows", "paired-128-384-98"),
    "old-collision": ("strain-velocity-collision 128 32", BASE.parent/"collision/strain/velocity/rows",
                      "collision-128-32"),
}


def cases(end):
    require(end in ENDS, "unregistered endpoint")
    fine = [(64, 384), (128, 384), (128, 768)]
    return ([(16, 384), (32, 384)] if end == 98 else [])+fine


def key(n, clock, end):
    require((n, clock) in cases(end), "unregistered strain case")
    return f"strain-{n}-{clock}-{end}"


def speeds(before, after, d):
    """Closing speed beyond the smallest strain rate among a layer and its two neighbours."""
    rate = [2*max(0., u.h-v.h)/d/(u.h+v.h) for u, v in zip(before, after)]
    n = len(rate)
    return [(x-min(rate[i-1], x, rate[(i+1) % n]))*(u.h+v.h)/2
            for i, (x, u, v) in enumerate(zip(rate, before, after))]


def stress(before, after, d):
    """Terms for the unchanged step checks. The widths come from the recorded faces."""
    require(len(before) == len(after) > 2 and d > 0, "strain stencil")
    terms = []
    for u, v, w in zip(before, after, speeds(before, after, d)):
        ratio = (v.h/u.h)**(1-m.GAMMA)
        heat = 2*u.m/(u.h+v.h)*w*w*(u.h-v.h) if w else 0.
        scale = 2*ratio/(1+ratio)
        extra = scale*2*u.m/(u.h+v.h)*w*w
        terms.append((m.pressure_star(u, v)+extra, heat, scale*heat, 2*heat/((1+ratio)*u.internal)))
    return terms


def oscillation(state):
    """Pressure variation around the period over that of a single peak. One means no extra extrema."""
    p = [u.p for u in state.gas]
    return math.fsum(abs(x-p[i-1]) for i, x in enumerate(p))/(2*(max(p)-min(p)))


def inventory(meta, files, through):
    binary = meta["binaries"]["sheet-force"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["codegen_units"] == 16 and meta["lto"] == "off",
            "build identity")
    groups = [{key(n, clock, e) for e in ENDS if e <= stop for n, clock in cases(e)}
              for stop in ENDS if stop >= through]
    require(set(meta["runs"]) in groups and set(files) == {k+".txt.gz" for k in meta["runs"]},
            "strain inventory")
    return binary


def packet(packed, job, binary, n, clock, end):
    """Check the receipt and the new tag, then present the body to the shared readers."""
    name = key(n, clock, end)
    require(job["name"] == f"om26-{GROUP}{end}-{name}.1" and job["group"] == GROUP+str(end)
            and job["args"] == ["timeout", "1800", "./solver", "strain", str(n), str(clock), str(end)]
            and job["inputs"] == {"solver": binary} and job["return_code"] == 0
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["compression"] == "gzip" and job["trailing_lfs_removed"] == 0, "receipt "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "resources "+name)
    raw = gzip.decompress(packed)
    require(sha256(packed).hexdigest() == job["archived_sha256"]
            and sha256(raw).hexdigest() == job["output_sha256"], "digest "+name)
    c.split(raw, n, clock, end, TAG)
    return b"STREAM_V1"+raw[len(TAG):]


def controls(folder, build):
    meta, _ = replay.read(folder/"provenance.json")
    require(all(meta[k] == build[k] for k in BUILD), "different control build")
    kinds = [k.split("-")[0] for k in meta["runs"]]
    require({k: kinds.count(k) for k in kinds} == {"old": len(OLD), "reader": 5, "rust": 39},
            "control inventory")
    for name, job in meta["runs"].items():
        require(job["return_code"] == 0 and job["cpu"] == job["threads"] == 1, name+" receipt")
        if name in OLD:
            command, rows, reference = OLD[name]
            archived = json.loads((rows/"provenance.json").read_bytes())["runs"][reference]
            require(job["args"] == ["timeout", "1800", "./solver", *command.split()]
                    and job["inputs"] == {"solver": meta["binaries"]["sheet-force"]}
                    and job["output_sha256"] == archived["output_sha256"], "changed output "+name)
            continue
        raw = (folder/(name+".txt")).read_bytes()
        require(sha256(raw).hexdigest() == job["output_sha256"], name+" digest")
        if name.startswith("rust-"):
            require(job["inputs"] == {"solver": meta["binaries"]["sheet-force-tests"]}
                    and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw, name)
        else:
            for file in ("strain.py", "test_strain.py"):
                require(job["inputs"][file] == sha256((HERE/file).read_bytes()).hexdigest(), file)
            require(b"Ran 1 test in " in raw and raw.rstrip().endswith(b"\nOK"), name)
    return len(meta["runs"])


def prior(report, meta, end, previous):
    require(report["through"] == end and report["passed"] is True and report["prior_sha256"] == previous
            and report["revision"] == meta["revision"]
            and report["binary"] == meta["binaries"]["sheet-force"]
            and report["cases"].keys() == {key(n, clock, end) for n, clock in cases(end)}, "prior release")
    for name, item in report["cases"].items():
        require(all(item[k] == meta["runs"][name][k] for k in ("archived_sha256", "output_sha256")),
                "earlier history "+name)


def series(raw, mode, n, clock, end):
    return [s for s, _, _ in replay.records(raw, mode, n, clock, end)]


def references(n, clock, through):
    """The archived reversible start and the local-pressure history on the same grid and clock."""
    if n == r.N:
        folder = BASE/"refine/rows"
        meta = paired.reference("rows/provenance")
        raw, _, _ = replay.release(folder, meta, meta["binaries"]["sheet-force"], clock, through)
        return raw["smooth"], series(raw["relaxed"], "relaxed", n, clock, through)
    folder = BASE.parent/"precursor/rows"
    meta, _ = replay.read(folder/"provenance.json", c.MANIFEST)
    name = precursor.key(n, clock, 98)
    smooth = precursor.packet((folder/(name+".txt.gz")).read_bytes(), meta["runs"][name],
                              meta["binaries"]["sheet-force"], n, clock, 98)
    if n == 64:
        return smooth, replay.reference("relaxed")[:2*through+1]
    meta, _ = replay.read(BASE/"rows/provenance.json", STREAMS)
    name = c.key(n, clock, 98)
    raw = c.packet((BASE/"rows"/(name+".txt.gz")).read_bytes(), meta["runs"][name],
                   meta["binaries"]["sheet-force"], n, clock, 98)
    return smooth, series(raw, "relaxed", n, clock, 98)


def audit(raw, n, clock, end, scalar):
    """Rebuild every state, load, path, impulse and work term with the strain law."""
    states, rows, steps = [], [], []
    for j, (state, info, loads) in enumerate(replay.records(raw, "relaxed", n, clock, end)):
        try:
            states.append(state)
            rows.append(stream.boundary(state, states[0]))
            if j:
                steps.append(stream.advance(states[-2], state, rows[-2], rows[-1], info, loads,
                                            coupled=stress))
        except (ValueError, ArithmeticError) as exc:
            raise ValueError(f"{key(n, clock, end)} step {j}: {exc}") from exc
    require(len(steps) == end*clock//192 == len(states)-1, "step inventory")
    largest = {k: max(abs(s[k]) for s in steps) for k in steps[0]}
    largest.update({k: max(abs(s[k]) for s in rows) for k in ("momentum", "net_force", "max_field_error")})
    totals = {k: math.fsum(s[k] for s in steps) for k in
              ("heat", "excess_internal", "internal_change", "kinetic_change", "binding_change",
               "gravity_work", "pressure_work", "mech_residual", "expansion_residual")}
    return dict(n=n, clock=clock, end=end, steps=len(steps), boundaries=len(rows), initial=rows[0],
                final=rows[-1], max_abs=largest, signed_totals=totals,
                iterations=dict(total=sum(s["iterations"] for s in steps),
                                largest=max(s["iterations"] for s in steps)),
                min_ratio=min(s["min_ratio"] for s in steps), oscillation=oscillation(states[-1]),
                support16=r.restrict(states[-1], 16), profiles=r.measure(states, clock),
                scalar_crosscheck_max=replay.crosscheck(states, scalar), passed=True), states


def release(directory, meta, binary, n, clock, through, smooth):
    """Check the start against the reversible run and every shorter history byte for byte."""
    prefixes, last = {}, None
    for end in ENDS:
        if end > through:
            break
        name = key(n, clock, end)
        body = packet((directory/(name+".txt.gz")).read_bytes(), meta["runs"][name], binary, n, clock, end)
        start = c.opening(smooth, body, n, clock, end)
        if last:
            prefixes[str(last[0])] = c.prefix(last[1], body, n, clock, last[0], end)
        last = end, body
    return body, start, prefixes


def review(directory, through):
    import fast
    meta, _ = replay.read(directory/"provenance.json")
    binary = inventory(meta, (p.name for p in directory.glob("strain-*")), through)
    checked, previous = controls(directory.parent/"controls", meta), None
    for end in ENDS:
        if end >= through:
            break
        report, digest = replay.read(directory.parent/f"through-{end}.json")
        prior(report, meta, end, previous)
        previous = digest
    results, local, states, profiles, heating = {}, {}, {}, {}, {}
    scalar = m.field
    with replay.evaluator(fast.field):
        for n, clock in cases(through):
            name = key(n, clock, through)
            smooth, old = references(n, clock, through)
            raw, start, prefixes = release(directory, meta, binary, n, clock, through, smooth)
            item, new = audit(raw, n, clock, through, scalar)
            job, screen = meta["runs"][name], r.measure(old, clock)
            results[name] = dict(item, initial_sha256=start, prefix_sha256=prefixes,
                                 archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"])
            local[name] = dict(final=screen["final"], reversal_a=screen["reversal_a"],
                               oscillation=oscillation(old[-1]), counts=screen["screen"]["counts"],
                               after_reversal=screen["screen"]["after_reversal"],
                               simultaneous=len(screen["screen"]["simultaneous_steps"]))
            if through == 98:
                control = series(smooth, "smooth", n, clock, 98)[-1]
                heating[name] = dict(strain=r.thermal(control, new[-1]), local=r.thermal(control, old[-1]),
                                     reversible_oscillation=oscillation(control))
            if n == 64:
                states[64], profiles[64] = old, screen
                own = new, item["profiles"]["screen"]
            elif n == 128:
                states[clock], profiles[clock] = new, item["profiles"]
    grid = replay.paired(own[0], states[384], 1, (own[1], profiles[384]["screen"]))
    time = replay.paired(states[384], states[768], 2, [profiles[k]["screen"] for k in (384, 768)])
    shared = paired.common(states, profiles, through)
    for summary in shared["summaries"].values():
        summary["strain_minus_local_gap"] = summary.pop("paired_minus_original_gap")
    return dict(through=through, binary=binary, revision=meta["revision"], prior_sha256=previous,
                controls=checked, cases=results, local=local, heating=heating, grid=grid, time=time,
                physical_intervals=shared, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=ENDS, required=True, type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows, args.through), sort_keys=True, allow_nan=False,
                         separators=(",", ":")))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error) as exc:
        parser.exit(1, f"invalid strain comparison: {exc}\n")
