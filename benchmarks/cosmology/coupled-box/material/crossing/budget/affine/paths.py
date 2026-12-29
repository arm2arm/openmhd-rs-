#!/usr/bin/env python3
"""Replay compression sources and jump tests on the three authenticated material histories."""
from collections import Counter
import json
from math import fsum, isclose, log1p
from pathlib import Path
import sys
import zlib

from source import accounting, corrected, four_way, require

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import budget
from budget import refine, replay, widths

FIXED = "7905da4697a00103644eed362fae59226360fc57afb9f78949cafcb2c1f4c417"
WINDOWS = {"pre": (0, 196), "fold": (196, 197), "post": (197, 384), "late": (288, 384)}
K0 = refine.m.K0


def offsets(history):
    source, states, track, packets = history
    n, clock = source["n"], source["steps"]
    stride = clock//384
    shifts = [[0.]*n]
    changed = [states[0].gas]
    mass = fsum(g.m for g in states[0].gas)
    steps = []
    error = 0.
    for j, packet in enumerate(packets):
        old, new = states[j].gas, states[j+1].gas
        require(packet["old"] == old and packet["new"] == new, "changed material path")
        changes = [corrected(a, b, delta, packet["drift"], K0)
                   for a, b, delta in zip(old, new, shifts[-1])]
        delta, native, exact, errors = zip(*changes)
        error = max(error, *errors)
        shifts.append(delta)
        # Recompute only pressure and K. The flank integrator uses x, m, q and p.
        altered = [b._replace(entropy=b.entropy+d, p=b.p*(1+d/b.entropy)) for b, d in zip(new, delta)]
        changed.append(altered)
        steps.append(dict(exact=fsum(g.m*k for g, k in zip(new, exact))/(mass*K0),
                          accepted=fsum(g.m*k for g, k in zip(new, native))/(mass*K0),
                          ratios=[v/e for v, e in zip(native, exact) if e > 0]))
    windows = {}
    for key, (a, b) in WINDOWS.items():
        first, last = a*stride, b*stride
        span = steps[first:last]
        raw = fsum(g.m*(g.entropy-f.entropy) for g, f in
                   zip(states[last].gas, states[first].gas))/(mass*K0)
        exact, accepted = (fsum(r[name] for r in span) for name in ("exact", "accepted"))
        require(isclose(raw, accepted, abs_tol=1e-10, rel_tol=1e-10), "window K reconstruction")
        ratios = [v for r in span for v in r["ratios"]]
        windows[key] = dict(recorded=raw, accepted=accepted, exact=exact,
                            compressions=len(ratios), minimum_ratio=min(ratios, default=None),
                            work_offset=exact-accepted)
    shifts_log = [log1p(d/u.entropy) for state, row in zip(states, shifts)
                  for u, d in zip(state.gas, row)]
    return dict(source=source, windows=windows, max_local_error=error,
                max_log_k_change=max(shifts_log), final_offset_by_label=list(shifts[-1])), changed


def tables(history, reports):
    _, states, _, packets = history
    rows = []
    for i in range(384):
        gas = [s.gas for s in states[2*i:2*i+3]]
        drifts = [p["drift"] for p in packets[2*i:2*i+2]]
        values = []
        for j in range(0, 128, 2):
            masses = [u.m for u in gas[0][j:j+2]]
            widths_by_time = [[u.h for u in cells[j:j+2]] for cells in gas]
            values.append((fsum(masses), four_way(masses, widths_by_time, drifts)))
        mass = fsum(m for m, _ in values)
        rows.append({k: fsum(m*row[k] for m, row in values)/(mass*K0) for k in values[0][1]})
    windows = {}
    for key, (a, b) in WINDOWS.items():
        table = {k: fsum(row[k] for row in rows[a:b]) for k in rows[0]}
        native, exact = ({name: data["windows"][key][term] for name, data in reports.items()}
                         for term in ("recorded", "exact"))
        windows[key] = dict(first=a, last=b, sources=table, attribution=accounting(native, exact, table))
    return windows


def compare(samples):
    """The two gaps are comparable only if both tests reached the entropy screen."""
    counts = Counter((a[0], b[0]) for a, b in samples)
    common = [(a[1], b[1]) for a, b in samples if a[1] is not None and b[1] is not None]
    changes = [b-a for a, b in common]
    return dict(rows=len(samples), transitions={f"{a} to {b}": n for (a, b), n in counts.items()},
                original_overlap=sum(a[0] == "overlap" for a, _ in samples),
                imposed_overlap=sum(b[0] == "overlap" for _, b in samples),
                comparable=len(common), smaller=sum(c < 0 for c in changes),
                larger=sum(c > 0 for c in changes), original_gap=widths.stats([a for a, _ in common]),
                imposed_gap=widths.stats([b for _, b in common]), gap_change=widths.stats(changes))


def native(history, corrected_gas, side, sign):
    _, states, track, _ = history
    pairs = []
    for j, row in track.items():
        point = row[side]
        baseline = widths.compact(point)
        regions = widths.bounds(states[j].gas, point, sign)
        if regions is None:
            # There was no complete stencil to perturb. Keep the missing-support reason.
            pairs.append((baseline, baseline))
            continue
        before = widths.fixed(states[j].gas, regions, sign)[0]
        widths.identical(baseline, widths.compact(before))
        after = widths.fixed(corrected_gas[j], regions, sign)[0]
        pairs.append((baseline, widths.compact(after)))
    require(len(pairs) == len(track), "incomplete native screen")
    return compare(pairs)


def fixed(archived, histories, changed, side, sign):
    groups = {k: [] for k in ("coarse", "384_eos", "384_log", "768_eos", "768_log")}
    for row in archived["rows"]:
        if row["side"] != side:
            continue
        j = row["step"]
        site = histories["64-384"][2][j][side]
        regions = widths.bounds(histories["64-384"][1][j].gas, site, sign)
        widths.identical(regions, row["intervals"])
        if regions is None:
            for k, seq in groups.items():
                sample = row["samples"][k]
                require(sample[1] is None, "unexpected reference support")
                seq.append((sample, sample))
            continue
        for key, history in histories.items():
            n, clock = map(int, key.split("-"))
            index = j*(clock//384)
            gas = history[1][index].gas
            before, after = (widths.fixed(cells, regions, sign) for cells in (gas, changed[key][index]))
            for t, suffix in enumerate(("eos", "log")):
                k = "coarse" if n == 64 else f"{clock}_{suffix}"
                sample = row["samples"][k]
                widths.identical(sample, widths.compact(before[t]))
                if n != 64 or t == 0:
                    groups[k].append((sample, widths.compact(after[t])))
    require(all(len(seq) == 188 for seq in groups.values()), "fixed coverage")
    result = {k: compare(seq) for k, seq in groups.items()}
    for k in ("384_eos", "384_log", "768_eos", "768_log"):
        common = [(a[1], b[1], c[1], d[1]) for (a, b), (c, d) in zip(groups["coarse"], groups[k])
                  if all(row[1] is not None for row in (a, b, c, d))]
        result[k]["refinement"] = dict(comparable=len(common),
            larger_original=sum(c > a for a, b, c, d in common),
            larger_imposed=sum(d > b for a, b, c, d in common),
            imposed_change=widths.stats([d-b for a, b, c, d in common]))
    return result


def review():
    baseline, pin = replay.read(budget.BASE/"refine/widths.json", FIXED)
    histories = {f"{n}-{clock}": budget.history(n, clock) for n, clock in budget.SAMPLES}
    coarse = histories["64-384"][1]
    require(coarse[196].a < .4 < coarse[197].a, "fold bracket")
    reports, changed = {}, {}
    for name, history in histories.items():
        info, states, track, _ = history
        stride = info["steps"]//384
        require(len(track) == (375 if stride == 2 else 188), "post-fold coverage")
        for a, b in zip(coarse, states[::stride]):
            widths.identical(a.a, b.a)
        for i, old in enumerate(coarse[0].gas):
            count = info["n"]//64
            children = states[0].gas[count*i:count*(i+1)]
            widths.identical(old.x, children[0].x)
            widths.identical(old.m, fsum(u.m for u in children))
        reports[name], changed[name] = offsets(history)
        reports[name]["native"] = {side: native(history, changed[name], side, sign)
                                   for side, sign in refine.front.SIDES}
    supports = {side: fixed(baseline, histories, changed, side, sign) for side, sign in refine.front.SIDES}
    return dict(fixed_sha256=pin, histories=reports, fixed=supports,
                windows=tables(histories["128-768"], reports), coupled_solution=False)


if __name__ == "__main__":
    try:
        print(json.dumps(review(), allow_nan=False, sort_keys=True, indent=2))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError, EOFError,
            zlib.error, UnicodeError) as exc:
        sys.exit("invalid fixed-path archive: "+str(exc))
