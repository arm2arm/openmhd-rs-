#!/usr/bin/env python3
"""Measure moving-window traction and irreversible heating in three archived sheets."""
from collections import Counter
import json
from math import fsum
from pathlib import Path
import sys
import zlib

import exchange
from exchange import require
import localize

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path[:0] = [str(BASE/"refine"), str(BASE/"relaxed")]
import refine
import relaxed
import replay
import widths


PINS = {
    "relaxed": replay.PINS["relaxed"],
    "refine": ("2ce829c0f80c22aff92dfa7417750edc7184951cd31720e3886d5be0e70bf2a2",
               "88a127cff992b887958fe9529636dbbf778ae9a63f8716f6c8ef2330a4a770eb"),
}
SAMPLES = ((64, 384), (128, 384), (128, 768))


def history(n, clock):
    group = "relaxed" if n == 64 else "refine"
    folder = BASE/group
    rows = folder/"rows"
    meta, manifest = replay.read(rows/"provenance.json", PINS[group][0])
    result, report = replay.read(folder/"through-192.json", PINS[group][1])
    reader, args = (relaxed, (clock, 192)) if n == 64 else (refine, ("relaxed", clock, 192))
    key = reader.key(*args)
    binary = meta["binaries"]["sheet-force"]
    case, job = result["cases"][key], meta["runs"][key]
    require(result["passed"] and case["passed"] and case["steps"] == clock
            and result["binary"] == binary and result["revision"] == meta["revision"]
            and all(job[k] == case[k] for k in ("archived_sha256", "output_sha256")),
            "unreleased history "+key)
    raw = reader.packet((rows/(key+".txt.gz")).read_bytes(), job, binary, *args)
    states, steps, sources = zip(*replay.records(raw, "relaxed", n, clock, 192))
    require(len(states) == clock+1, "full interval coverage")
    profiles = refine.measure(states, clock)
    if n == 64:
        final = replay.read(BASE/"refine"/"through-192.json", PINS["refine"][1])[0]
        saved = final["reference_profiles"]
    else:
        saved = case["profiles"]
    widths.identical(profiles, saved)
    track = {row["step"]: row for row in profiles["screen"]["track"]}
    packets, errors = [], {}
    for i, step in enumerate(steps[1:], 1):
        info = exchange.step(states[i-1].gas, states[i].gas, step.drift,
                             step.before+step.after, sources[i])
        info["drift"] = step.drift
        for k, v in info["worst"].items():
            errors[k] = max(v, errors.get(k, 0.))
        packets.append(info)
    source = dict(key=key, manifest_sha256=manifest, report_sha256=report, binary=binary,
                  native_sha256=job["output_sha256"], workflow=job["name"], n=n, steps=clock,
                  max_error=errors, original_jump_counts=profiles["screen"]["counts"])
    return source, states, track, packets


def bounds(f, stretch):
    return [stretch*(f-1), stretch*(f+1)]


def interval(data, coarse, j, side, sign):
    source, states, track, packets = data
    stride = source["steps"]//384
    first, last = stride*j, stride*(j+1)
    parts = packets[first:last]
    require(len(parts) == stride, "interval coverage")
    moments = [localize.measure(p["edges"], p["weights"], sign) for p in parts]
    summary = exchange.pooled(moments)
    row = dict(step=j, a=states[first].a, b=states[last].a, production=summary,
               substeps=moments, windows={})
    for key, records, factor, length in [
            ("native", track, stride, 1),
            ("common", coarse, 1, source["n"]//64)]:
        u, v = (records[s*factor][side] for s in (j, j+1))
        if u["face"] is None or v["face"] is None:
            row["windows"][key] = None
            continue
        opening, closing = bounds(u["face"], length), bounds(v["face"], length)
        totals = exchange.moving(parts, opening, closing, sign)
        position = sign*(u["x"]-.5)
        fraction = totals["production"]/summary["amount"] if summary["amount"] else None
        require(fraction is None or 0 <= fraction <= 1+1e-12, "invalid entropy capture")
        row["windows"][key] = dict(totals, opening_peak=position, decision=u["joint"],
                                    production_fraction=fraction,
                                    displacement=(summary["center"]-position if fraction is not None
                                                  else None))
    return row


def overall(rows):
    results = dict(intervals=len(rows), start=rows[0]["a"], end=rows[-1]["b"],
                   production=exchange.pooled([r["production"] for r in rows]))
    live = [r["production"] for r in rows if r["production"]["amount"]]
    for k in ("center", "rms"):
        results["mean_"+k] = fsum(v[k] for v in live)/len(live) if live else None
    for name in ("native", "common"):
        pairs = [(r, r["windows"][name]) for r in rows if r["windows"][name] is not None]
        total = fsum(r["production"]["amount"] for r, _ in pairs)
        contained = fsum(w["production"] for _, w in pairs)
        data = dict(supported=len(pairs), changes=sum(w["labels"] != w["closing_labels"]
                                                     for _, w in pairs),
                    production_captured=contained/total if total else None,
                    opening_decisions=dict(Counter(w["decision"] for _, w in pairs)))
        for key in ("momentum", "energy"):
            terms = [w[key] for _, w in pairs]
            summary = {}
            for term in (*exchange.TERMS, "reindex", "storage"):
                values = [entry[term] for entry in terms]
                summary[term] = dict(signed=fsum(values), absolute=fsum(map(abs, values)))
            summary["max_residual"] = max((abs(entry["residual"]) for entry in terms), default=0.)
            data[key] = summary
        results[name] = data
    return results


def review():
    cases = {}
    calib = localize.calibration(BASE.parent/"collision")
    runs = {pair: history(*pair) for pair in SAMPLES}
    _, ref, coarse, _ = runs[64, 384]
    start = min(coarse)
    require(start == 197 and set(coarse) == set(range(start, 385)), "post-fold coverage")
    for (n, clock), data in runs.items():
        source, states, _, _ = data
        jump = clock//384
        for i, state in enumerate(ref):
            exchange.residual(states[i*jump].a-state.a, 1e-14, "unmatched epochs")
        initial = states[0].gas
        for i, u in enumerate(ref[0].gas):
            children = initial[i*(n//64):(i+1)*(n//64)]
            exchange.residual(children[0].x-u.x, 1e-14, "non-nested faces")
            exchange.residual(fsum(c.m for c in children)-u.m, 1e-14, "non-nested masses")
        sides = {}
        for side, sign in refine.front.SIDES:
            rows = [interval(data, coarse, j, side, sign) for j in range(start, 384)]
            sides[side] = dict(full=overall(rows), late=overall(rows[288-start:]), rows=rows)
        cases[f"{n}-{clock}"] = dict(source=source, sides=sides)
    return dict(calibration=calib, cases=cases, first_common=start, final_common=384,
                ideal_shock_accepted=None)


if __name__ == "__main__":
    try:
        print(json.dumps(review(), allow_nan=False, sort_keys=True, indent=2))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError, EOFError,
            zlib.error, UnicodeError) as exc:
        sys.exit("invalid material archive: "+str(exc))
