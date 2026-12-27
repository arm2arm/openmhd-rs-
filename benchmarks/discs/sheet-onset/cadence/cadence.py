#!/usr/bin/env python3
"""Measure quadrature sensitivity without changing any accepted trace step."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


BASE = Path(__file__).resolve().parents[1] / "trace"
if (BASE / "compare.py").is_file():
    sys.path.insert(0, str(BASE))
import compare as trace


d, o, require = trace.d, trace.d.o, trace.require
DECISION = "f18130ad597911727e2a89084afc4ba4ddbb2307828d36f30d096ec3473fda4f"
MANIFEST = "46a13c511e585c659a2efae911f4b168a7f7833aada6b7d412082c9808b21cff"
FAILED = sorted(f"g2-{m}-{cap}-6/4-5" for m in ("lead", "phase") for cap in d.CAPS)


def prior():
    decision = (BASE / "results.json").read_bytes()
    receipts = (BASE / "rows" / "provenance.json").read_bytes()
    require(sha256(decision).hexdigest() == DECISION and sha256(receipts).hexdigest() == MANIFEST,
            "changed trace decision or manifest")
    original, meta = json.loads(decision), json.loads(receipts)
    replay = trace.review(BASE / "rows")
    for result in (original, replay):
        require(result["passed"] is False and result["numerical"] is False and result["transport"] is None
                and result["through"] == 6 and result["binary"] == meta["binaries"]["sheet-onset"]
                and result["revision"] == meta["revision"] and result["failed_windows"] == FAILED
                and trace.failures(result["cases"]) == FAILED, "changed trace verdict")
    for key, case in original["cases"].items():
        require(case["windows"] == replay["cases"][key]["windows"], key+" changed trace windows")
        for span, w in case["windows"].items():
            require(abs(w["residual"]) < .1*w["cooling"] and
                    (abs(w["cooling_law"]/w["cooling"]-1) < .001) == w["passed"], "trace gates")
    return original, meta["runs"]


def packet(directory, job, binary, name, mode, cap):
    # Check the real command before adapting only its verb to the trace receipt reader.
    args = ["timeout", "5400", "./solver", "cadence", name, mode, str(cap), "6"]
    require(job["args"] == args, "cadence command")
    args[3] = "trace"
    return d.packet(directory, dict(job, args=args), binary, name, mode, cap, 6, trace=True)


def thermal(line, k, dt, previous, gamma):
    step, t, p, low, high, cooled = o.cooled.numbers(line, "THERM", 6)
    require(line.split()[1] == str(k) and step == k and 0 < low <= p <= high, "thermal state")
    error = 0.
    if previous is None:
        require(k == t == dt == cooled == 0, "thermal origin")
    else:
        require(k == previous["steps"]+1 and t == previous["t"]+dt > previous["t"]
                and cooled > previous["cooled"], "thermal clock or loss")
        x = dt/(2*o.cooled.BETA)
        loss = (-previous["pressure"]*math.expm1(-x)+p*math.expm1(x))/(gamma-1)
        error = (cooled-previous["cooled"])-loss
        require(abs(error) <= 1e-12, "split cooling source")
    return dict(steps=k, t=t, pressure=p, p_min=low, p_max=high, cooled=cooled, error=error)


def fine_sample(line, i, state, previous, gamma):
    # Adapt only the fixed-clock step field. The original validator's index is in sixteenths.
    fields = line.split()
    require(len(fields) == len(o.COLUMNS)+1 and fields[0] == "FINE"
            and fields[2] == str(state["steps"]) and state["t"] == i/64, "fine clock")
    fields[0], fields[2] = "ROW", str(4*i)
    row = o.record(" ".join(fields), i/4, gamma, previous)
    row["steps"] = state["steps"]
    if previous is not None:
        require(abs(row["blend_work"]-previous["blend_work"]) <= row["blend_peak"]/64+1e-12,
                "fine blend quadrature")
    mismatch = max(abs(row[k]-state[k]) for k in ("pressure", "p_min", "p_max"))
    require(mismatch <= 1e-11 and row["cooled"] == state["cooled"], "thermal/fine discrepancy")
    return row, mismatch


class History:
    def __init__(self, gamma):
        self.gamma = gamma
        self.steps, self.fine = [], []
        self.max_error = 0.

    def observe(self, stream, k, dt):
        state = thermal(next(stream, ""), k, dt, self.steps[-1] if self.steps else None, self.gamma)
        self.steps.append(state)
        if state["t"]*64 != int(state["t"]*64):
            return
        i = len(self.fine)
        row, error = fine_sample(next(stream, ""), i, state, self.fine[-1] if i else None, self.gamma)
        self.max_error = max(self.max_error, error)
        self.fine.append(row)
        if i % 4 == 0:
            line = next(stream, "")
            legacy = dict(zip(o.COLUMNS, o.cooled.numbers(line, "ROW", len(o.COLUMNS))))
            peak = max(r["blend_peak"] for r in self.fine[-4:])
            require(legacy == dict(row, blend_peak=peak), "fine/legacy discrepancy")
            yield line

    def strip(self, stream):
        header = next(stream, "")
        require(header.startswith("SHEET_CADENCE_V1 "), "cadence header")
        yield header.replace("SHEET_CADENCE_V1 ", "SHEET_TRACE_V1 ", 1)
        yield next(stream, "")
        yield from self.observe(stream, 0, 0.)
        # d.read validates the unmodified TRY/LIMIT sequence, clock, and all other lines.
        for line in stream:
            yield line
            if line.startswith("TRY "):
                _, k, dt, verdict, count, _, _ = line.split()
                for _ in range(int(count)):
                    yield next(stream, "")
                if verdict == "ok":
                    yield from self.observe(stream, int(k), float(dt))

    def diagnostics(self):
        return dict(thermal_samples=len(self.steps), fine_samples=len(self.fine),
                    max_thermal_discrepancy=self.max_error,
                    max_abs_source_error=max(abs(r["error"]) for r in self.steps),
                    cumulative_source_error=math.fsum(r["error"] for r in self.steps))


def window(rows, gamma, rate):
    require(rate in (16, 32, 64) and len(rows) >= 2
            and all(r["t"] == rows[0]["t"]+i/rate for i, r in enumerate(rows)), "window clock")
    # o.window uses actual elapsed time and a normalized trapezoid for all means.
    # Only its two unnormalized integrals hard-code 1/16. Their ratio is unchanged.
    w = o.window(rows, gamma)
    for k in ("integrated_variance", "integrated_variance_y"):
        w[k] *= 16/rate
    w["pressure_error"] = w["cooling_law"]/w["cooling"]-1
    return w


def accepted(steps, gamma):
    width = steps[-1]["t"]-steps[0]["t"]
    cooling = (steps[-1]["cooled"]-steps[0]["cooled"])/width
    pressure = math.fsum((b["t"]-a["t"])*(a["pressure"]+b["pressure"])/2
                         for a, b in zip(steps, steps[1:]))/width
    law = pressure/((gamma-1)*o.cooled.BETA)
    error = law/cooling-1
    return dict(steps=len(steps)-1, pressure=pressure, cooling=cooling, cooling_law=law,
                pressure_error=error, passed=abs(error) < .001)


def limits(mid, fine, actual):
    dp = abs(mid["pressure_error"]-fine["pressure_error"])
    ds = abs(fine["pressure_error"]-actual["pressure_error"])
    dr = abs(mid["residual_over_cooling"]-fine["residual_over_cooling"])
    tests = dict(physical_32=mid["passed"], physical_64=fine["passed"], accepted=actual["passed"],
                 pressure_32_64=dp < .0005, pressure_64_accepted=ds < .0005, residual_32_64=dr < .025)
    return dict(pressure_32_64=dp, pressure_64_accepted=ds, residual_32_64=dr,
                tests=tests, passed=all(tests.values()))


def measure(history, legacy):
    result = {}
    for span, old in legacy.items():
        a, b = map(int, span.split("-"))
        rows = history.fine[a*64:b*64+1]
        steps = history.steps[rows[0]["steps"]:rows[-1]["steps"]+1]
        samples = {str(r): window(rows[::64//r], history.gamma, r) for r in (16, 32, 64)}
        require(samples["16"] == dict(old, pressure_error=old["cooling_law"]/old["cooling"]-1),
                span+" changed legacy quadrature")
        actual = accepted(steps, history.gamma)
        require(actual["cooling"] == old["cooling"], "accepted cooling")
        result[span] = dict(samples=samples, accepted=actual, **limits(samples["32"], samples["64"], actual))
    return result


def review(directory):
    old, jobs = prior()
    meta = json.loads((directory / "provenance.json").read_bytes())
    binary, runs = meta["binaries"]["sheet-onset"], meta["runs"]
    require(d.HASH.fullmatch(binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]), "build")
    physical = {k for k, job in runs.items() if k.startswith(("g2-", "g53-", "control-"))
                or job["args"][2:4] == ["./solver", "cadence"]}
    require(physical == trace.CASES.keys() == {p.name[:-7] for p in directory.glob("*.txt.gz")},
            "cadence inventory")
    fixed, cases = d.references(), {}
    for key, (name, mode, cap) in trace.CASES.items():
        history = History(d.fixed.GAMMA[name])
        current = packet(directory, runs[key], binary, name, mode, cap)
        previous = d.packet(BASE / "rows", jobs[key], old["binary"], name, mode, cap, 6, trace=True)
        stream = trace.matched(history.strip(current), previous, full=True)
        legacy = d.read(stream, name, mode, cap, 6, binary, fixed[f"{name}-{mode}"][:1], trace=True)
        require(len(history.steps) == legacy["steps"]+1 and len(history.fine) == 385
                and legacy["windows"] == old["cases"][key]["windows"], key+" physical identity")
        windows = measure(history, legacy.pop("windows"))
        cases[key] = dict(windows=windows, passed=all(w["passed"] for w in windows.values()),
                          legacy=legacy, physical_identity=True, **history.diagnostics())
    failed = trace.failures(cases)
    return dict(through=6, binary=binary, revision=meta["revision"], cases=cases,
                baseline=dict(decision_sha256=DECISION, manifest_sha256=MANIFEST, binary=old["binary"],
                              revision=old["revision"], passed=False, failed_windows=FAILED),
                failed_windows=failed, numerical=not failed, transport=None, passed=not failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    result = review(parser.parse_args().rows)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if result["passed"] else 1)
