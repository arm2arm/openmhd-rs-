"""Measure differences already in the archives and those from a single clock change."""
import argparse
import json
from math import ceil, fsum, hypot, log, log2, sqrt
from pathlib import Path
from statistics import median

from audit import load, traces
from positions import delta, distance, extract
from stage import CLOCKS, EPOCHS, ids


def length(vectors):
    return [hypot(*v) for v in vectors]


def rms(values):
    return sqrt(fsum(v*v for v in values)/len(values))


def stats(numbers):
    values = list(numbers.values())
    return dict(median=median(values), rms=rms(values), maximum=max(values),
                maximum_id=max(numbers, key=numbers.get))


def vector_sum(rows):
    return [fsum(v[k] for v in rows) for k in range(3)]


def impulses(records):
    short = vector_sum([delta(s["q_open"], s["q_close"]) for s in records])
    pm = vector_sum([v for s in records for v in (delta(s["q0"], s["q_open"]),
                                                 delta(s["q_close"], s["q1"]))])
    own = vector_sum([s["short"][s["bin"]] for s in records])
    fast = vector_sum([q for s in records for q in s["short"][s["bin"]+1:]])
    return short, pm, fast, own


def snapshot(data, phase, a, key):
    x, y = [data[f"a{phase}-{k}"] for k in ("coarse", key)]
    dx = {i: distance(x[i]["x"], y[i]["x"]) for i in ids()}
    dv = {i: hypot(*delta(x[i]["q"], y[i]["q"]))/a for i in ids()}
    return dict(dx=stats(dx), dv=stats(dv), above_softening=[i for i in ids() if dx[i] > .02])


def field(x, y, name):
    v = [x[i][0][name] for i in ids()]
    diff = [delta(x[i][0][name], y[i][0][name]) for i in ids()]
    return rms(length(diff)) / rms(length(v))


def response(x, y):
    """Both step sequences here share the initial positions, momenta and final time."""
    values = {k: {} for k in ("dx", "dq", "dshort", "dpm", "dfaster", "d_own_bin")}
    fixed = []
    for i in ids():
        left, right = x[i], y[i]
        if left[0]["bin"] == right[0]["bin"]:
            fixed.append(i)
        values["dx"][i] = distance(left[-1]["x1"], right[-1]["x1"])
        values["dq"][i] = hypot(*delta(left[-1]["q1"], right[-1]["q1"]))
        for k, u, v in zip(("dshort", "dpm", "dfaster", "d_own_bin"), impulses(left), impulses(right), strict=True):
            values[k][i] = hypot(*delta(u, v))
    return dict(by_id=values, stats={k: stats(v) for k, v in values.items()},
                first_bin_unchanged=fixed, steps=len(y[ids()[0]]))


def local_path(x, original, shadow):
    """A local restart on coarse input isolates the response at fixed starting state."""
    def rms_difference(left, right, field):
        vectors = [delta(left[i][-1][field], right[i][-1][field], field == "x1") for i in ids()]
        return rms(length(vectors))

    return {k: dict(history=rms_difference(x, original, k),
                    same_input=rms_difference(x, shadow, k),
                    same_clock=rms_difference(shadow, original, k)) for k in ("x1", "q1")}


def ratios(row, eta):
    a0, a1 = row["start"], row["end"]
    width = (log(a1) - log(a0)) / 2**row["bin"]
    hubble = 100. * sqrt(.308/a1**3 + .692)
    left = width * sqrt(hypot(*row["g0"]) / (2 * eta * .02 * a0**3)) / hubble
    right = width * sqrt(hypot(*row["g1"]) / (2 * eta * .02 * a1**3)) / hubble
    return width, left, right


def clock_summary(rows, eta):
    entries = []
    for i, series in rows.items():
        for step, row in enumerate(series, 1):
            _, first, last = ratios(row, eta)
            entries.append(dict(id=i, step=step, bin=row["bin"], opening=first, closing=last,
                                halvings=ceil(log2(last)) if last > 1 else 0))
    return dict(count=len(entries), largest_opening=max(entries, key=lambda x: x["opening"]),
                largest_closing=max(entries, key=lambda x: x["closing"]),
                above=[e for e in entries if e["closing"] > 1])


def summarize(data, saved):
    jobs = {**load("late.json"), **load("windows.json")}
    records = [r for case in data.values() for series in case.values() for r in series]
    out = dict(selections=ids(), rows=len(records),
               max_residual=max(r["residual"] for r in records),
               max_momentum_error=max(json.loads(j["progress"])["momentum_error"] for j in jobs.values()),
               snapshots={}, windows={},
               bound={k: clock_summary(rows, float(jobs[k]["plan"]["command"][6]))
                      for k, rows in data.items()})
    for phase, epoch in enumerate((*EPOCHS, 1.), 1):
        out["snapshots"][phase] = {k: snapshot(saved, phase, epoch, k) for k in CLOCKS[1:]}
    for phase in (1, 2):
        coarse = data[f"a{phase}-coarse"]
        current = out["windows"][phase] = {}
        for key in CLOCKS[1:]:
            original, matched = data[f"a{phase}-{key}"], data[f"s{phase}-{key}"]
            row = current[key] = dict(common=response(coarse, matched),
                                      relative_g=field(coarse, original, "g0"),
                                      relative_pm=field(coarse, original, "pm0"))
            if key == "local":
                row["local_path"] = local_path(coarse, original, matched)
    return out


def particle_table(data):
    jobs = {**load("late.json"), **load("windows.json")}
    print("case", "id", "step", "bin", "dln_a", "R0", "R1", "g", "pm", "dq_short", "dq_pm",
          "dq_faster", "dx_from_coarse", "dv_from_coarse", sep="\t")
    for key, rows in data.items():
        coarse_key = "late-coarse" if key.startswith("late") else f"a{key[1]}-coarse"
        for i in ids():
            base = data[coarse_key][i][0]
            for j, r in enumerate(rows[i], 1):
                values = [*ratios(r, float(jobs[key]["plan"]["command"][6])),
                          hypot(*r["g0"]), hypot(*r["pm0"]), *length(impulses([r])[:3])]
                # Only first steps have the same starting epoch on every clock.
                shifts = ["-", "-"] if j > 1 else [
                    f'{distance(base["x0"], r["x0"]):.12g}',
                    f'{hypot(*delta(base["q0"], r["q0"]))/r["start"]:.12g}']
                print(key, i, j, r["bin"], *(f"{v:.12g}" for v in values), *shifts, sep="\t")


def closing_table(summary):
    print("case", "records", "above_one", "id", "step", "bin", "R0", "R1", "halvings", sep="\t")
    for key, result in summary["bound"].items():
        row = result["largest_closing"]
        print(key, result["count"], len(result["above"]), row["id"], row["step"], row["bin"],
              f'{row["opening"]:.12g}', f'{row["closing"]:.12g}', row["halvings"], sep="\t")


def response_table(summary):
    print("case", "id", "dx", "dq", "dshort", "dpm", "dfaster", "d_own_bin", sep="\t")
    for phase, results in summary["windows"].items():
        for key, result in results.items():
            columns = result["common"]["by_id"]
            for i in ids():
                print(f"s{phase}-{key}", i, *(f"{v[i]:.12g}" for v in columns.values()), sep="\t")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--staged", type=Path, help="recreate all native inputs first with stage.py")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--table", action="store_true")
    mode.add_argument("--closing", action="store_true")
    mode.add_argument("--response", action="store_true")
    options = cli.parse_args()
    measured = traces(options.staged)
    if options.table:
        particle_table(measured)
    else:
        summary = summarize(measured, extract())
        if options.closing:
            closing_table(summary)
        elif options.response:
            response_table(summary)
        else:
            print(json.dumps(summary, sort_keys=True, indent=2, allow_nan=False))
