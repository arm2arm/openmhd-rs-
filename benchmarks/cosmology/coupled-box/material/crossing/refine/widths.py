#!/usr/bin/env python3
"""Compare native jump screens on common archived epochs and fixed physical intervals."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
from statistics import median
import sys
import zlib


HERE = Path(__file__).resolve().parent
if (HERE.parent/"jump"/"entropy_jump.py").is_file():
    sys.path[:0] = [str(HERE.parent/"jump"), str(HERE.parent.parent/"collision")]
import entropy_jump
import front


def require(ok, label):
    if not ok:
        raise ValueError(label)


def identical(x, y):
    """Match the original categorical decisions exactly. Return max absolute roundoff."""
    if isinstance(x, dict):
        require(isinstance(y, dict) and x.keys() == y.keys(), "changed field inventory")
        return max((identical(x[k], y[k]) for k in x), default=0.)
    if isinstance(x, (list, tuple)):
        require(isinstance(y, (list, tuple)) and len(x) == len(y), "changed sequence")
        return max((identical(a, b) for a, b in zip(x, y)), default=0.)
    if type(x) is float:
        require(type(y) is float and math.isfinite(x) and math.isfinite(y)
                and math.isclose(x, y, rel_tol=1e-12, abs_tol=1e-14), "changed measured value")
        return abs(x-y)
    require(type(x) is type(y) and x == y, "changed observation")
    return 0.


def bounds(gas, site, sign):
    """Return coarse physical intervals in original outward stencil order."""
    require(sign in (-1, 1) and len(gas) % 2 == 0, "side or grid")
    if site["reason"] in ("no_drop", "insufficient_cells"):
        return None
    n = len(gas)
    f = site["face"]
    require(type(f) is int and 3 <= sign*(f-n//2) <= n//2-3, "missing reference support")
    origin = f if sign == 1 else f-1
    indices = [origin+sign*k for k in (-3, -2, 1, 2)]
    return [(gas[i].x, gas[(i+1) % n].x+(i == n-1)) for i in indices]


def integrate(gas, a, b):
    """Integrate constant rho and P and linear nodal q on the given unwrapped interval."""
    require(math.isfinite(a) and math.isfinite(b) and a < b and gas, "invalid target")
    terms = []
    for i, u in enumerate(gas):
        v = gas[(i+1) % len(gas)]
        right = v.x+(i == len(gas)-1)
        h = right-u.x
        require(math.isfinite(h) and h > 0, "crossed gas faces")
        lo, hi = max(a, u.x), min(b, right)
        if hi <= lo:
            continue
        require(all(math.isfinite(t) for t in (u.m, u.p, u.q, v.q))
                and min(u.m, u.p) > 0, "invalid source")
        rho = u.m/h
        # The average of the two interpolated end velocities is the exact integral per length.
        weight = ((lo-u.x)+(hi-u.x))/(2*h)
        q = (1-weight)*u.q+weight*v.q
        length = hi-lo
        mass = rho*length
        terms.append((length, mass, u.p*length, mass*q, mass*math.log(u.p/rho**front.GAMMA)))
    require(terms, "no coverage")
    width, mass, pv, momentum, log_k = map(math.fsum, zip(*terms))
    require(math.isclose(width, b-a, rel_tol=1e-12, abs_tol=1e-14)
            and min(mass, pv) > 0, "incomplete interval")
    rho, p = mass/(b-a), pv/(b-a)
    eos, geometric = p/rho**front.GAMMA, math.exp(log_k/mass)
    q = momentum/mass
    require(all(math.isfinite(t) for t in (rho, p, q, eos, geometric))
            and min(eos, geometric) > 0, "invalid averaged state")
    return rho, p, q, eos, geometric


def fixed(gas, intervals, sign):
    """Run both entropy definitions on the same four averaged states."""
    require(len(intervals) == 4 and sign in (-1, 1), "flank inventory")
    cells = [integrate(gas, *pair) for pair in intervals]

    def judge(index):
        values = [(u[0], u[1], u[index], sign*u[2]) for u in cells]
        jump = front.jump(values[:2], values[2:])
        if jump["reason"] == "possible":
            jump["entropy"] = entropy_jump.check(jump)
            require(jump["entropy"]["status"] != "density_disjoint", "inconsistent density")
        jump["joint"] = jump.get("entropy", {}).get("status", jump["reason"])
        return jump

    return judge(3), judge(4), max(abs(math.log(u[3]/u[4])) for u in cells)


def compact(site):
    """Positive gap is a lower-bound entropy deficit, never a new jump decision."""
    if site is None:
        return ["no_reference_support", None, None]
    if site["reason"] != "possible":
        return [site["joint"], None, None]
    test = site["entropy"]
    upper = test["entropy_ratio"][1]
    pressure = entropy_jump.required(test["pressure_density_ratio"][0])
    return [site["joint"], test["required_entropy_ratio"][0]/upper-1, pressure/upper-1]


def stats(values):
    data = [v for v in values if v is not None]
    require(all(map(math.isfinite, data)), "nonfinite gap")
    return dict(count=len(data), missing=len(values)-len(data), minimum=min(data) if data else None,
                median=median(data) if data else None, maximum=max(data) if data else None)


def summarize(rows):
    """Keep gap availability visible when either member of a pair changes screen status."""
    require(rows, "empty measurement")
    keys = list(rows[0]["samples"])
    require(all(r["samples"].keys() == set(keys) for r in rows), "comparison inventory")
    groups, paired = {}, {}
    for key in keys:
        samples = [r["samples"][key] for r in rows]
        groups[key] = dict(counts=Counter(s[0] for s in samples), gap=stats([s[1] for s in samples]),
                           pressure_gap=stats([s[2] for s in samples]))
    for clock in (384, 768):
        native, eos, log = (f"{clock}_{k}" for k in ("native", "eos", "log"))
        for left, right in ((native, "coarse"), (eos, "coarse"), (eos, native), (log, eos)):
            pairs = [(r["samples"][left][1], r["samples"][right][1]) for r in rows]
            paired[left+"_minus_"+right] = stats([a-b if a is not None and b is not None else None
                                                   for a, b in pairs])
    return dict(frames=len(rows), groups=groups, paired=paired)


def row_at(j, side, sign, states, tracks):
    original = tracks[64][j][side]
    gas = states[64][j].gas
    intervals = bounds(gas, original, sign)
    errors = []
    if intervals is not None:
        target = {k: v for k, v in original.items() if k not in ("face", "x", "log_pressure_drop")}
        for mapped in fixed(gas, intervals, sign)[:2]:
            errors.append(identical(target, mapped))
    samples, mix = dict(coarse=compact(original)), {}
    for clock in (384, 768):
        step = j*(clock//384)
        identical(states[64][j].a, states[clock][step].a)
        samples[f"{clock}_native"] = compact(tracks[clock][step][side])
        eos, log, delta = ((None, None, None) if intervals is None
                           else fixed(states[clock][step].gas, intervals, sign))
        samples[f"{clock}_eos"], samples[f"{clock}_log"] = compact(eos), compact(log)
        mix[str(clock)] = delta
    return dict(step=j, a=states[64][j].a, side=side, face=original["face"], intervals=intervals,
                samples=samples, max_abs_log_mixing=mix, self_max_abs=max(errors) if errors else None)


def review(directory, through):
    import refine as r
    import replay

    require(through in (128, 192), "endpoint")
    meta, manifest = replay.read(directory/"provenance.json")
    binary = r.inventory(meta, (p.name for p in directory.glob("refine-*")), through)
    stages = [e for e in r.ENDS if e <= through]
    reports, decisions = {}, {}
    previous = None
    for end in stages:
        report, digest = replay.read(directory.parent/f"through-{end}.json")
        r.prior(report, meta, end, previous)
        require(report["reference_pins"] == {k: list(v) for k, v in replay.PINS.items()}
                and report["reference_entropy_sha256"] == replay.ENTROPY, "historical pins")
        reports[end], decisions[str(end)], previous = report, digest, digest

    states = {64: replay.reference("relaxed")[:2*through+1]}
    receipts = {}
    starts = set()
    for clock in r.CLOCKS:
        raw, start, prefixes = replay.release(directory, meta, binary, clock, through)
        starts.add(start)
        for end in stages:
            for mode in r.MODES[end]:
                name = r.key(mode, clock, end)
                item = reports[end]["cases"][name]
                expected = {k: v for k, v in prefixes.items() if int(k) < end}
                require(item["initial_sha256"] == start and item["prefix_sha256"] == expected,
                        "changed initial or prefix record")
                receipts[name] = {k: item[k] for k in ("output_sha256", "archived_sha256")}
        states[clock] = [s for s, _, _ in replay.records(raw["relaxed"], "relaxed", r.N, clock, through)]
        del raw
    require(len(starts) == 1, "initial records across clocks")

    tracks = {}
    for group, series in states.items():
        clock = 384 if group == 64 else group
        require(len(series) == clock*through//192+1, "missing trajectory states")
        for end in stages:
            if group == 64:
                archived = reports[end]["reference_profiles"]
            else:
                archived = reports[end]["cases"][r.key("relaxed", clock, end)]["profiles"]
            rebuilt = r.measure(series[:end*clock//192+1], clock)
            identical(archived, rebuilt)
        tracks[group] = {row["step"]: row for row in rebuilt["screen"]["track"]}
    samples = [row_at(j, side, sign, states, tracks)
               for j, state in enumerate(states[64]) if state.a > .4 for side, sign in front.SIDES]
    summaries = {}
    for end in stages[1:]:
        data = {}
        for side, _ in front.SIDES:
            rows = [s for s in samples if s["side"] == side and s["step"] <= 2*end]
            require(len(rows) == reports[end]["reference_profiles"]["screen"]["frames"], "missing common epoch")
            data[side] = summarize(rows)
        summaries[str(end)] = data

    old, _ = replay.read(r.BASE/"relaxed"/"rows"/"provenance.json", replay.PINS["relaxed"][0])
    name = "relaxed-64-384-192"
    receipts[name] = {k: old["runs"][name][k] for k in ("output_sha256", "archived_sha256")}
    reference = dict(binary=old["binaries"]["sheet-force"], revision=old["revision"],
                     manifest_sha256=replay.PINS["relaxed"][0], decision_sha256=replay.PINS["relaxed"][1],
                     entropy_sha256=replay.ENTROPY)
    return dict(through=through, reference=reference, revision=meta["revision"], binary=binary,
                manifest_sha256=manifest, reports_sha256=decisions, inputs=receipts,
                sample_columns=["joint", "gap", "pressure_gap"], summaries=summaries, rows=samples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=(128, 192), required=True, type=int)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.rows, args.through), sort_keys=True, allow_nan=False, separators=(",", ":")))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError,
            AttributeError, zlib.error) as exc:
        parser.exit(1, f"invalid fixed-support comparison: {exc}\n")
