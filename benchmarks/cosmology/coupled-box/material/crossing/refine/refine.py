#!/usr/bin/env python3
"""Compare the bounded 128-layer refinement to the released material histories."""
import argparse
from collections import Counter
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
if (BASE/"crossing.py").is_file():
    sys.path[:0] = [str(BASE), str(BASE/"jump"), str(BASE.parent),
                    str(BASE.parent/"collision"), str(BASE.parent/"precursor")]
import crossing as c
from crossing import m, precursor, profiles, require, stream
import entropy_jump
from profiles import front


N = 128
CLOCKS = (384, 768)
ENDS = (98, 128, 192)
MODES = {98: ("smooth", "relaxed"), 128: ("relaxed",), 192: ("relaxed",)}
TAGS = {"smooth": b"MATERIAL_V1", "relaxed": b"STREAM_V1"}


def key(mode, clock, end):
    require(clock in CLOCKS and end in ENDS and mode in MODES[end], "unregistered refinement")
    return f"refine-{mode}-{N}-{clock}-{end}"


def names(end):
    return {key(mode, clock, end) for mode in MODES[end] for clock in CLOCKS}


def inventory(meta, files, through):
    binary = meta["binaries"]["sheet-force"]
    require(through in ENDS and re.fullmatch("[0-9a-f]{64}", binary)
            and re.fullmatch("[0-9a-f]{40}", meta["revision"]) and meta["profile"] == "release"
            and meta["codegen_units"] == 16 and meta["lto"] == "off", "build identity")
    actual = {k for k, v in meta["runs"].items() if k.startswith("refine-") or "refine" in v["args"]}
    groups = [set().union(*(names(e) for e in ENDS if e <= stop)) for stop in ENDS if stop >= through]
    require(actual in groups and set(files) == {n+".txt.gz" for n in actual}, "refinement inventory")
    return binary


def packet(packed, job, binary, mode, clock, end):
    name = key(mode, clock, end)
    args = ["timeout", "1800", "./solver", "refine", mode, str(N), str(clock), str(end)]
    lfs = job["trailing_lfs_removed"]
    require(job["inputs"] == {"solver": binary} and job["args"] == args
            and all(type(job[k]) is int for k in ("return_code", "cpu", "threads"))
            and job["return_code"] == 0 and job["threads"] == job["cpu"] == 1
            and job["memory"] == "2Gi" and job["compression"] == "gzip"
            and type(lfs) is int and lfs in (0, 1), "receipt "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "resources "+name)
    require(sha256(packed).hexdigest() == job["archived_sha256"], "archive digest "+name)
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"], "native digest "+name)
    c.split(raw, N, clock, end, TAGS[mode])
    return raw


def prior(report, meta, end, previous):
    """Check every preceding decision against its own stage and original job identities."""
    require(report["through"] == end and report["passed"] is True
            and report["binary"] == meta["binaries"]["sheet-force"]
            and report["revision"] == meta["revision"] and report["cases"].keys() == names(end)
            and report["prior_sha256"] == previous, "earlier release")
    for mode in MODES[end]:
        for clock in CLOCKS:
            name = key(mode, clock, end)
            job, item = meta["runs"][name], report["cases"][name]
            count = end*clock//192
            require(item["passed"] is True and item["steps"] == count and item["boundaries"] == count+1
                    and (item["mode"], item["clock"], item["n"], item["end"]) == (mode, clock, N, end)
                    and all(item[k] == job[k] for k in ("output_sha256", "archived_sha256")),
                    "prior case "+name)


def restrict(state, count):
    """Integrate on nested initial material intervals. q is linear on each layer."""
    gas = state.gas
    n = len(gas)
    require(n >= count > 0 and n % count == 0, "non-nested material supports")
    stride = n//count
    out = {k: [] for k in ("mass", "width", "density", "pressure", "q", "internal",
                           "kinetic", "mean_log_k")}
    for i in range(0, n, stride):
        group = gas[i:i+stride]
        j = (i+stride) % n
        h = gas[j].x+(j == 0)-gas[i].x
        mass = math.fsum(u.m for u in group)
        require(h > 0 and mass > 0, "invalid restricted layer")
        m.check((h,), (math.fsum(u.h for u in group),), "restricted width")
        p = math.fsum(u.p*u.h for u in group)
        momentum = math.fsum(u.m*(u.q+gas[(i+k+1) % n].q)/2 for k, u in enumerate(group))
        log_k = math.fsum(u.m*math.log(u.entropy/m.K0) for u in group)
        values = (mass, h, mass/h, p/h, momentum/mass, math.fsum(u.internal for u in group),
                  math.fsum(u.kinetic for u in group), log_k/mass)
        for column, value in zip(out.values(), values):
            column.append(value)
    m.check([math.fsum(out[k]) for k in ("mass", "width", "internal", "kinetic")],
            (m.GAS, 1., state.internal, state.gas_ke), "restricted totals")
    return out


def thermal(smooth, relaxed):
    """Two denominators distinguish irreversible heating from a change of trajectory."""
    m.check((smooth.a,), (relaxed.a,), "heating epoch")
    m.check([u.m for u in smooth.gas], [v.m for v in relaxed.gas], "heating labels")
    require(min(smooth.internal, relaxed.internal) > 0, "internal energy")
    stats = profiles.statistics(profiles.layers(relaxed.gas), [u.m for u in relaxed.gas])
    result = dict(a=smooth.a, reversible=smooth.internal, dissipative=relaxed.internal,
                  excess_over_reversible=relaxed.internal/smooth.internal-1, **stats)
    for k in ("density", "pressure"):
        def central(gas):
            j = len(gas)//2
            pair = gas[j-1:j+1]
            return math.fsum(u.m if k == "density" else u.p*u.h for u in pair)/math.fsum(u.h for u in pair)
        result["relative_central_"+k] = central(relaxed.gas)/central(smooth.gas)-1
    return result


def candidate(cells, sign):
    site = profiles.candidate(cells, sign)
    if site["reason"] == "possible":
        site["entropy"] = entropy_jump.check(site)
        require(site["entropy"]["status"] != "density_disjoint", "conflicting density decision")
    site["joint"] = site["entropy"]["status"] if "entropy" in site else site["reason"]
    return site


def trajectory(track, reversal):
    """Preserve both tests at each actual moving face. Never fit a speed to indices."""
    both, segments, counts, after, original = [], {}, {}, {}, {}
    for side, sign in front.SIDES:
        seq = []
        counts[side], after[side], original[side] = Counter(), Counter(), Counter()
        for row in track:
            s = row[side]
            original[side][s["reason"]] += 1
            counts[side][s["joint"]] += 1
            if reversal is not None and row["a"] >= reversal:
                after[side][s["joint"]] += 1
            if not seq or seq[-1]["face"] != s["face"]:
                seq.append(dict(face=s["face"], first=row["step"], first_x=s["x"]))
            dx = sign*(s["x"]-seq[-1]["first_x"]) if s["x"] is not None else None
            seq[-1].update(last=row["step"], last_x=s["x"], outward_change=dx)
        segments[side] = seq
    for row in track:
        if all(row[side]["joint"] == "overlap" for side, _ in front.SIDES):
            both.append(row["step"])
    return dict(frames=len(track), counts=counts, original_counts=original, simultaneous_steps=both,
                after_reversal=after if reversal is not None else None, segments=segments, track=track)


def measure(states, clock):
    """The last pre-fold boundary can differ by one fine step from END=98."""
    n = len(states[0].gas)
    masses = [u.m for u in states[0].gas]
    scales = [s.a for s in states]
    gaps = [s.dm[n//2+1].x-s.dm[n//2-1].x for s in states]
    pre, reversal, bracket = profiles.timing(scales, gaps)
    snapshots, track = [], []
    for j, state in enumerate(states):
        m.check((state.a,), (m.A0*2.5**(j/clock),), "profile epoch")
        require(len(state.dm) == n and [u.m for u in state.gas] == masses, "profile inventory")
        gas = profiles.layers(state.gas)
        snapshots.append(dict(step=j, a=state.a, **profiles.statistics(gas, masses)))
        if state.a > profiles.FOLD:
            row = {side: candidate(gas, sign) for side, sign in front.SIDES}
            track.append(dict(step=j, a=state.a, **row))
    require(len(track) == len(states)-1-pre, "missing post-fold frames")
    low = min(snapshots, key=lambda s: s["minimum_k"])
    return dict(initial=snapshots[0], pre_fold=snapshots[pre], final=snapshots[-1],
                pre_reversal=snapshots[bracket["step"]] if bracket else None,
                reversal_a=reversal, reversal_bracket=bracket,
                worst=dict(step=low["step"], a=low["a"], i=low["minimum_i"], ratio=low["minimum_k"]),
                screen=trajectory(track, reversal))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=ENDS, type=int, required=True)
    parser.add_argument("--scalar", action="store_true", help="use the original scalar gravity integrals")
    args = parser.parse_args()
    try:
        from replay import review
        result = review(args.rows, args.through, args.scalar)
        print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error, ImportError) as exc:
        parser.exit(1, f"invalid refinement archive: {exc}\n")


if __name__ == "__main__":
    main()
