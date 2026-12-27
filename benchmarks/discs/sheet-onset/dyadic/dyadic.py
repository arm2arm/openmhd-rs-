#!/usr/bin/env python3
"""Replay attempted dyadic sheet steps, their rollback witnesses and sampled physical histories."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
if (HERE.parent / "onset.py").is_file():
    sys.path[:0] = [str(HERE.parent), str(HERE.parent / "limits")]
import limits as fixed
import onset as o


require = o.require
CAPS = (256, 512)
MIN_DT = 2**-16
HASH = re.compile("[0-9a-f]{64}")


def packet(directory, job, binary, name, mode, cap, end, *, trace=False, prefix=""):
    """Stream each capture, retaining only a pair of earlier/current lines for prefix comparison."""
    key = f"{prefix}{name}-{mode}-{cap}-{end}"
    args = ["timeout", "5400", "./solver", "trace" if trace else "dyadic", name, mode, str(cap), str(end)]
    yield from capture(directory, key, job, binary, args, "2Gi")


def capture(directory, key, job, binary, args, memory):
    """Authenticate the archived and original bytes of a complete run."""
    path = directory / (key + ".txt.gz")
    lfs = job["trailing_lfs_removed"]
    require(job["return_code"] == 0 and job["inputs"] == {"solver": binary}
            and job["args"] == args and job["threads"] == job["cpu"] == 1
            and job["memory"] == memory and job["compression"] == "gzip"
            and lfs in (0, 1), key + " receipt")
    stored, output = sha256(), sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            stored.update(chunk)
    require(stored.hexdigest() == job["archived_sha256"], key + " archive digest")
    with gzip.open(path, "rb") as f:
        for line in f:
            output.update(line)
            yield line.decode("ascii")
    output.update(b"\n"*lfs)
    require(output.hexdigest() == job["output_sha256"], key + " stdout digest")


def references():
    """Only cap 256 follows the frozen baseline clock, up to its first rejected trial."""
    source = (fixed.ORIGINAL / "provenance.json").read_bytes()
    require(sha256(source).hexdigest() == fixed.ORIGINAL_MANIFEST, "changed onset manifest")
    meta = json.loads(source)
    binary = meta["binaries"]["sheet-onset"]
    result = {key: fixed.reference(meta, key) for key in fixed.STOPS}
    for name in fixed.GAMMA:
        key = name+"-axis-6"
        raw = o.packet(fixed.ORIGINAL, key, meta["runs"][key], binary, name, "axis", 6)
        lines = raw.decode("ascii").splitlines()
        require(lines[0] == f"SHEET_ONSET_V1 {name} axis 6 {binary}"
                and lines[1].split() == ["COLUMNS", *o.COLUMNS] and lines[99] == f"CELLS {o.N**2}"
                and lines[-1].split() == ["COMPLETE", lines[-2].split()[1]], "axis reference")
        result[name+"-axis"] = [fixed.state(line.split(), i*16, o.COLUMNS)
                                for i, line in enumerate(lines[2:99])]
    return result


def verdict(transport_cost, total):
    require(math.isfinite(total) and abs(total-fixed.CAP) > 1e-13
            and abs(transport_cost-fixed.CAP) > 1e-13, "ambiguous threshold")
    if transport_cost > fixed.CAP:
        return "transport"
    return "face" if total > fixed.CAP else "ok"


def stage(parts, k, j, start, dt, gamma, *, n=o.N):
    # The fixed-clock reader assumes a 1/256 interval and a face rejection.
    # Here either check may reject and time follows the accepted increments.
    require(len(parts) == 10 and parts[:3] == ["LIMIT", str(k), str(j)], "stage sequence")
    cell = int(parts[4])
    t, signal, transport, low, high, conductance = fixed.numbers([parts[3], *parts[5:]])
    require(t == start + (0., 1., 0.5)[j-1]*dt and 0 <= cell < n**2, "stage epoch or cell")
    require(0 < low <= 1 <= high and min(signal, transport, conductance) > 0, "stage bounds")
    r = (o.S*t) % 1
    expected = 2*o.cooled.CHI*(2-r*(1-r))
    h = o.L/n
    viscous = 4*o.cooled.NU*high/(low*h**2)
    thermal = (gamma-1)*expected/(low*h**2)
    errors = dict(conductance=fixed.compare(conductance, expected, "conductance"),
                  transport=fixed.compare(transport, viscous+thermal, "transport rate"))
    rate = signal+transport
    status = verdict(dt*transport, dt*rate)
    require(status == verdict(dt*(viscous+thermal), dt*(signal+viscous+thermal)),
            "independent classification changed")
    return dict(step=k, stage=j, time=t, dt=dt, cell=cell, signal=signal, transport=transport,
                low=low, high=high, conductance=conductance, viscous=viscous, thermal=thermal,
                signal_cost=dt*signal, transport_cost=dt*transport, viscous_cost=dt*viscous,
                thermal_cost=dt*thermal, rate=rate, total=dt*rate, verdict=status), errors


class Clock:
    def __init__(self, cap, gamma, *, square=None):
        if square is None:
            require(cap in CAPS, "unregistered starting rate")
            self.n = o.N
        else:
            require(square in (128, 192, 256) and cap in (512, 1024), "square clock or grid")
            self.n = square
        self.dt, self.gamma = 1/cap, gamma
        self.t, self.steps, self.evaluations = 0., 0, 0
        self.rejections = []
        self.peak_rate = self.peak_cost = None
        self.errors = dict(conductance=0., transport=0., extrema=0., original=0.)

    def attempt(self, take, target, sampled):
        k, dt = self.steps+1, self.dt
        parts = take().split()
        require(len(parts) == 7 and parts[:2] == ["TRY", str(k)], "trial sequence")
        size, result, count, before, after = parts[2:]
        count = int(count)
        require(float(size) == dt and dt >= MIN_DT and self.t+dt <= target
                and 1 <= count <= 3, "trial clock or count")
        if result == "ok":
            require(count == 3 and before == after == "-", "accepted trial")
        else:
            require(result in ("face", "transport") and HASH.fullmatch(before)
                    and before == after, "rejected trial rollback")
            if self.rejections and self.rejections[-1]["step"] == k:
                require(before == self.rejections[-1]["after"], "rollback between retries")
        evaluations = []
        for j in range(1, count+1):
            row, mismatch = stage(take().split(), k, j, self.t, dt, self.gamma, n=self.n)
            require(row["verdict"] == (result if j == count else "ok"), "wrong first failing stage")
            if j == 1 and self.t == sampled["t"]:
                # Half cooling does not change the density.
                mismatch["extrema"] = max(fixed.compare(row[a], sampled[b], "opening density")
                                          for a, b in (("low", "rho_min"), ("high", "rho_max")))
            for key, error in mismatch.items():
                self.errors[key] = max(self.errors[key], error)
            evaluations.append(row)
        self.evaluations += count
        if result == "ok":
            for row in evaluations:
                if self.peak_rate is None or row["rate"] > self.peak_rate["rate"]:
                    self.peak_rate = row
                if self.peak_cost is None or row["total"] > self.peak_cost["total"]:
                    self.peak_cost = row
            self.t += dt
            self.steps = k
        else:
            require(dt > MIN_DT, "cannot halve below registered floor")
            self.rejections.append(dict(step=k, start=self.t, dt=dt, verdict=result, stage=count,
                                        before=before, after=after, evaluations=evaluations))
            self.dt /= 2

    def baseline(self, name, mode):
        if mode == "axis":
            require(not self.rejections or self.rejections[0]["start"] >= 6., "early axis rejection")
        else:
            require(self.rejections, "missing original rejection")
            first = self.rejections[0]
            require(first["step"] == fixed.STOPS[f"{name}-{mode}"] and first["stage"] == 2
                    and first["verdict"] == "face", "different original rejection")


def sample(line, index, clock, rows, original):
    parts = line.split()
    require(len(parts) == 1+len(o.COLUMNS) and parts[2] == str(clock.steps)
            and clock.t == index/16, "wrong accepted sample clock")
    # Check the real step count above before adapting the fixed-clock API.
    parts[2] = str(index*16)
    row = o.record(" ".join(parts), index, clock.gamma, rows[-1] if rows else None)
    row["steps"] = clock.steps
    if index < len(original):
        errors = [fixed.compare(row[k], original[index][k], f"original ROW {index} {k}")
                  for k in o.COLUMNS]
        clock.errors["original"] = max(clock.errors["original"], max(errors))
    rows.append(row)


def windows(rows, gamma, end):
    spans = [(a, a+1) for a in range(end)] + [(a, a+6) for a in range(0, end, 6)]
    spans.extend((0, b) for b in range(12, end+1, 6))
    return {f"{a}-{b}": o.window(rows[a*16:b*16+1], gamma) for a, b in spans}


def difference(a, b):
    require(a.keys() == b.keys(), "unmatched windows")
    return {span: {k: abs(row[k]-b[span][k]) for k in ("q", "alpha", "weighted", "transport")}
            for span, row in a.items()}


def finish(stream, digest):
    require(next(stream, "").split() == ["COMPLETE", digest] and next(stream, None) is None,
            "changed checkpoint or trailing records")


def read(stream, name, mode, cap, end, binary, original, previous=None, *, trace=False,
         square=None, on_frame=None):
    def header(stop):
        tag = "SHEET_TRACE_V1" if trace else "SHEET_DYADIC_V1"
        return f"{tag} {name} {mode} {cap} {stop} {binary}\n"

    require(next(stream, "") == header(end) and ((previous is None) == (end == 6)), "header or history")
    if previous is not None:
        require(next(previous, "") == header(end-6), "previous header")

    def take():
        line = next(stream, "")
        require(line, "truncated capture")
        if previous is not None:
            require(line == next(previous, ""), "changed shorter history")
        return line

    require(take().split() == ["COLUMNS", *o.COLUMNS], "columns")
    gamma = fixed.GAMMA[name]
    clock = Clock(cap, gamma, square=square)
    n = clock.n
    rows, checkpoints, checks = [], {}, {}
    for i in range(16*end+1):
        while clock.t < i/16:
            clock.attempt(take, i/16, rows[-1])
        sample(take(), i, clock, rows, original)
        if i == 0:
            checks[0] = o.compare(o.reconstruct(o.seed(n, gamma, mode), gamma, 0, n), rows[0])
        elif i % 96 == 0:
            t = i//16
            require(take() == f"CELLS {n**2}\n", "cell header")
            cells = [o.cooled.numbers(take(), "CELL", 5) for _ in range(n**2)]
            checks[t] = o.compare(o.reconstruct(cells, gamma, t, n), rows[-1])
            if on_frame is not None:
                on_frame(t, cells)
            match = re.fullmatch(r"CHECKPOINT ([0-9a-f]{64})\n", take())
            require(match, "checkpoint digest")
            checkpoints[t] = match[1]
            if t == end-6:
                finish(previous, match[1])
                previous = None
    finish(stream, checkpoints[end])
    if cap == 256 and not trace:
        clock.baseline(name, mode)
    intervals = windows(rows, gamma, end)
    contrast = {k: [r[k+"_max"]/r[k+"_min"] for r in rows] for k in ("rho", "p")}
    return dict(passed=all(w["passed"] for w in intervals.values()), windows=intervals,
                samples=len(rows), steps=clock.steps, min_dt=clock.dt,
                attempts=clock.steps+len(clock.rejections), evaluated_stages=clock.evaluations,
                peak_accepted_rate=clock.peak_rate, peak_accepted_cost=clock.peak_cost,
                rejections=clock.rejections, max_scaled_errors=clock.errors,
                original_rows=len(original), prefix_verified_through=end-6,
                checkpoints=checkpoints, reconstruction_max=checks,
                first_contrast={k: next((i/16 for i, x in enumerate(v) if x >= 1.25), None)
                                for k, v in contrast.items()},
                max_contrast={k: max(v) for k, v in contrast.items()},
                max_budget=max(r["budget"] for r in rows),
                max_gravity_error=max(abs(r["gravity_balance"]) for r in rows),
                max_blend_peak=max(r["blend_peak"] for r in rows))


def review(directory, end):
    baselines = references()
    meta = json.loads((directory / "provenance.json").read_bytes())
    binary = meta["binaries"]["sheet-onset"]
    require(HASH.fullmatch(binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and end in o.ENDS, "executable or endpoint")
    cases, screens, comparison = {}, {}, {}
    for stop in o.ENDS:
        if stop > end:
            break
        for name in fixed.GAMMA:
            for mode in o.MODES:
                base = f"{name}-{mode}"
                pair = []
                for cap in CAPS:
                    def load(epoch):
                        job = meta["runs"][f"{base}-{cap}-{epoch}"]
                        return packet(directory, job, binary, name, mode, cap, epoch)

                    key = f"{base}-{cap}-{stop}"
                    case = read(load(stop), name, mode, cap, stop, binary,
                                baselines[base] if cap == 256 else baselines[base][:1],
                                load(stop-6) if stop > 6 else None)
                    cases[key] = case
                    pair.append(case["windows"])
                    if mode != "axis" and stop > 6:
                        span = f"{stop-6}-{stop}"
                        axis = cases[f"{name}-axis-{cap}-{stop}"]
                        screens[key] = o.screen(case["windows"][span], axis["windows"][span])
                comparison[f"{base}-{stop}"] = difference(*pair)
    numerical = all(case["passed"] for case in cases.values())
    transport = all(s["passed"] for s in screens.values()) if end == 18 else None
    return dict(through=end, binary=binary, revision=meta["revision"],
                original_manifest=fixed.ORIGINAL_MANIFEST, cases=cases, screens=screens,
                absolute_cap_changes=comparison, numerical=numerical, transport=transport,
                passed=numerical and transport is not False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=o.ENDS, type=int, required=True)
    args = parser.parse_args()
    report = review(args.rows, args.through)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
