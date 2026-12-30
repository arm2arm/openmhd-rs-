"""Match a continuing rim-only trajectory against the saved Local and Drift states."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "face-zones"))
from regions import (GRID_REPORT, LL_RECORDS, METRICS, RULES, TOL, add_emf, census,
                     checked, contrast, control, parse_interval, profile, require, rows)
from bracket import close



def validate_frame(row, ref, initial):
    require(row["step"] == ref["step"] and row["fields"]["drift"] == ref["fields"]["drift"]
            and row["conservation"] == ref["conservation"] <= TOL, "changed reference gas")
    if initial:
        require(row["sha256"] == ref["sha256"] and
                row["fields"]["carried"] == ref["fields"]["local"], "changed starting frame")


def verify_update(data, start, end, rule):
    selected = data["rules"][rule]
    require(data["field_digest"] == start["digest"] and
            selected["native"]["final"] == end["digest"], "broken trajectory")
    for key in ("energy", "axial", "mean_over_scale"):
        require(abs(selected["emf"]["final"][key]-end[key]) <= TOL, "endpoint mismatch")


def origins(prior, step):
    body, = re.findall(rf"^INTERVAL {step}\n(.*?)^END_INTERVAL$", prior, re.M | re.S)
    return body


def select(text, n, tick):
    line, = rows(text, "RIM ")
    counts = census(n, tick)
    require(list(map(int, line[:-1])) == counts and int(line[-1]) > 0, "rim partition")
    return dict(counts=counts, selection_ns=int(line[-1]))


def observe(text, n, step, witness, start, end, name, rule, clock):
    data = add_emf(parse_interval(text, n, step, witness["initial_b2"],
                   dict(start, t=step/(64*n)), rule, RULES), text)
    profile(data, text, witness, step//(n//16), start)
    verify_update(data, start, end, rule)
    ns, = rows(text, "REPLAY_NS ")
    clock[name+"_ns"] = int(ns[0])
    require(len(ns) == 1 and int(ns[0]) > 0, "wall time")
    stages = rows(text, "DISTINCT ")
    active = clock["counts"][2]
    restored = 6*n**3-active
    require(len(stages) == 2, "wrong stages")
    for i, stage in enumerate(stages):
        k, kept, changed = map(int, stage)
        require(k == i and 0 <= kept <= active and 0 <= changed <= restored, "selected faces")
    return data


def metric(values, error):
    return {k: values[k] for k in ("energy", "axial", "mean_over_scale", "divergence_rms")} | {
        "translation": error}


def mesh(ref, job, archive):
    n = ref["n"]
    first = 11*(n//16)
    last = 13*(n//16)
    saved = {v["step"]: v for v in ref["frames"]}
    text = job["progress"]
    require(f"PAIR_N={n} " in job["args"][-1] and "1 passed; 0 failed" in text
            and "status 0" in job["receipt"]
            and sha256(text.encode()).hexdigest() == job["output_sha256"]
            and rows(text, "INITIAL ") == [[saved[first]["sha256"]]]
            and job["inputs"]["input.bin"] == saved[first]["sha256"], "run identity")
    frame_hash, = re.findall(r"^([0-9a-f]{64})  carried.bin.xz$", text, re.M)
    line, = [s[8:] for s in text.splitlines() if s.startswith("CARRIED ")]
    w = json.loads(line)
    require(w["n"] == n and w["initial_b2"] == ref["initial_b2"] and
            w["counts"] == ref["counts"] and
            [r["step"] for r in w["frames"]] == [0, *range(first, last+1)], "frame inventory")
    for row in w["frames"]:
        k = row["step"]
        validate_frame(row, saved[k], k in (0, first))
    live = {r["step"]: r["fields"]["carried"] for r in w["frames"]}
    blocks = re.findall(r"^BEGIN_STEP (\d+)\n(.*?)^END_STEP$", text, re.M | re.S)
    require([int(i) for i, _ in blocks] == list(range(first, last)), "step alignment")
    trials = {"reset": {}, "carry": {}}
    snapshots, clocks = {}, {}
    for value, block in blocks:
        step = int(value)
        tick = step//(n//16)
        timing = select(block, n, tick)
        clocks[step] = timing
        require(rows(block, "REFERENCE ") == [[saved[step+1]["sha256"]]], "Local reference")
        intro, tests = block.split("RESET\n")
        reset, carry = tests.split("CARRY\n")
        reset += "".join(s+"\n" for s in carry.splitlines() if s.startswith("GAS "))
        control(reset, origins(archive[f"n{n}-ll"]["progress"], step))
        current = saved[step]["fields"]
        after = saved[step+1]["fields"]
        plain = observe(reset, n, step, w, current["local"], after["local"], "local", "local", timing)
        new = observe(carry, n, step, w, live[step], live[step+1], "rim", "partial", timing)
        require(plain["gas"] == new["gas"] and intro.startswith("RIM "), "matched stages")
        trials["reset"][step], trials["carry"][step] = plain, new
        dd = origins(archive[f"n{n}-dd"]["progress"], step)
        if step == first:
            require(plain["prior"] == new["prior"] and all(
                plain["rules"][k]["hashes"]["opening_flux"] ==
                new["rules"][k]["hashes"]["opening_flux"] for k in RULES), "same initial state")
            snapshots[step] = dict(drift=metric(current["drift"], float(rows(dd, "STATE ")[0][-1])),
                                   local=metric(current["local"], plain["prior"]["translation"]),
                                   rim=metric(live[step], new["prior"]["translation"]))
        else:
            require(all(abs(snapshots[step][name]["translation"]-v["prior"]["translation"]) <= TOL
                    for name, v in (("local", plain), ("rim", new))), "translation continuity")
        snapshots[step+1] = dict(
            drift=metric(after["drift"], float(rows(dd, "EMF ")[0][-1])),
            local=metric(after["local"], plain["rules"]["local"]["emf"]["final"]["translation"]),
            rim=metric(live[step+1], new["rules"]["partial"]["emf"]["final"]["translation"]))
    for key in (12*n//16, 13*n//16):
        for name in ("local", "drift"):
            a, b = snapshots[key]["rim"], snapshots[key][name]
            snapshots[key]["versus_"+name] = dict(
                larger_loss=a["energy"] < b["energy"],
                larger_translation=a["translation"] > b["translation"],
                larger_divergence=[x > y for x, y in zip(a["divergence_rms"], b["divergence_rms"])])
    times = {key: sum(c[key] for c in clocks.values()) for key in ("local_ns", "rim_ns", "selection_ns")}
    times["ratio"] = (times["rim_ns"] + times["selection_ns"])/times["local_ns"]
    return dict(n=n, snapshots=snapshots, frames=w, digest=frame_hash, timings=clocks, cost=times), trials


def paired(lo, hi, name, tick, metric):
    return (hi["snapshots"][tick*2][name][metric] - lo["snapshots"][tick][name][metric])


def response(start, end, change):
    for k in METRICS:
        close(start[k], end[k], change[k])
    return dict(positive_change=change["axial"]["native_net"] > 0,
                positive_endpoint=end["axial"] > 0)


def comparison(jobs):
    previous = json.loads(checked("prior.json", GRID_REPORT))
    archive = json.loads(checked("ll.json", LL_RECORDS))
    require(len(jobs) == len({j["name"] for j in jobs.values()}) == 2 and
            len({j["inputs"]["solver"] for j in jobs.values()}) == 1, "two histories")
    (lo, coarse), (hi, fine) = [mesh(g, jobs[f'n{g["n"]}'], archive) for g in previous["grids"]]
    series = {tick: {name: {metric: paired(lo, hi, name, tick, metric) for metric in METRICS}
                     for name in ("drift", "local", "rim")} for tick in (11, 12, 13)}
    results = []
    for tick in (11, 12):
        changes = {key: contrast(coarse, fine, tick, path, rule) for key, path, rule in (
            ("local", "reset", "local"), ("drift_faces", "reset", "drift"),
            ("conditional", "reset", "partial"), ("rim", "carry", "partial"))}
        old = previous["windows"][tick-10]
        require(changes["local"] == old["pairs"]["ll"]["local"] and
                changes["drift_faces"] == old["pairs"]["ll"]["drift"], "original budgets")
        changes["drift"] = old["pairs"]["dd"]["drift"]
        verdict = {name: response(series[tick][name], series[tick+1][name], changes[name])
                   for name in ("drift", "local", "rim")}
        results.append(dict(start_tick=tick, changes=changes, signs=verdict))
    rules = [v for grid in (coarse, fine) for path in grid.values()
             for data in path.values() for v in data["rules"].values()]
    maxima = {k: max(v["checks"][k] for v in rules) for k in rules[0]["checks"]}
    maxima["native_fourier"] = max(v["native"]["prediction_error"] for v in rules)
    maxima["conservation"] = max(v["conservation"] for grid in (lo, hi)
                                  for v in grid["frames"]["frames"])
    return dict(grids=[lo, hi], series=series, windows=results, maxima=maxima)


if __name__ == "__main__":
    print(json.dumps(comparison(json.loads(Path("measurements.json").read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
