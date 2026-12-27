#!/usr/bin/env python3
"""Pressure sensitivity at recorded states only. The rejected step has no observation."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from slope import parts
from spectrum import bound

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
import stopped
from stopped import c, m, require, stream


def load(directory, data, report, n, clock):
    key = c.key(n, clock, 192)
    job = data["runs"][key]
    record = report["cases"][key]
    packed = (directory/(key+".txt.gz")).read_bytes()
    require(all(record[k] == job[k] for k in ("return_code", "output_sha256", "archived_sha256")),
            key+" changed receipt")
    binary = data["binaries"]["sheet-force"]
    if key == stopped.FAILED:
        prev = c.key(n, clock, 128)
        short = c.packet((directory/(prev+".txt.gz")).read_bytes(), data["runs"][prev], binary, n, clock, 128)
        raw, digest = stopped.partial(packed, job, binary, short)
        require(not record["completed"] and record["prefix_sha256"] == digest
                and record["accepted"] == stopped.LAST, key+" changed prefix")
    else:
        raw = c.packet(packed, job, binary, n, clock, 192)
        require(record["completed"] and record["accepted"] == clock, key+" incomplete")
    return raw.decode("ascii"), record


def interval(before, after, info, loads):
    n = len(before.gas)
    d = info.drift
    slopes = []
    for u, v, load in zip(before.gas, after.gas, loads):
        require(u.m == v.m, "changed mass")
        m.check((stream.pressure(u, v, d)[0],), (load.pressure,), "recorded pressure", 1e-10)
        slopes.append(parts(u.m, d, u.internal, u.h, v.h))
    weights = [0.5*d*d*sum(pair) for pair in slopes]
    mass = [u.m for u in before.gas]
    require(len(weights) == n and 1 <= info.iterations <= 32 and 0 <= info.dq <= 5e-13,
            "incomplete accepted iteration")
    return dict(a=after.a, iterations=int(info.iterations), change=info.dq,
                width=min(u.h for u in after.gas), pressure=max(u.p for u in after.gas),
                total=bound(mass, weights), reversible=bound(mass, [0.5*d*d*s for s, _ in slopes]))


def history(text, record, n, clock):
    source = m.Reader(text)
    m.check(source.row(f"STREAM_V1 {n} {clock} {clock}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [source.row(f"INITIAL {i}", 6) for i in range(n)]
    previous = source.state(0, n)
    m.initial(labels, previous)
    rows = []
    for j in range(1, record["accepted"]+1):
        info = m.Step(*source.row(f"STEP {j}", 13))
        m.check(info[:5], m.factors(j, clock), "clock")
        loads = [m.Load(*source.row(f"LOAD {i}", 4)) for i in range(n)]
        new = source.state(j, n)
        m.check((previous.a, new.a), (info.a, info.b), "endpoints")
        rows.append(dict(step=j, **interval(previous, new, info, loads)))
        previous = new
    terminal = f"END {clock}" if record["completed"] else stopped.ERROR
    require(next(source.lines, None) == terminal and next(source.lines, None) is None,
            "wrong endpoint or termination")
    require(len(rows) == record["balance"]["steps"]
            and max(r["iterations"] for r in rows) == record["balance"]["max_abs"]["iterations"]
            and rows[-1]["a"] == record["balance"]["final"]["a"], "changed accepted steps")
    return dict(rows=rows, completed=record["completed"], output_sha256=record["output_sha256"],
                largest=max(rows, key=lambda x: x["total"]["upper"]))


def review():
    directory = BASE/"rows"
    data = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=c.unique)
    binary = c.inventory(data, (p.name for p in directory.glob("stream-*")), 192)
    body = (BASE/"stopped.json").read_bytes()
    report = json.loads(body, object_pairs_hook=c.unique)
    require(report["failed"] == stopped.FAILED and report["passed"] is False
            and report["binary"] == binary and report["revision"] == data["revision"], "wrong study")
    cases, pairs = {}, {}
    for n in m.SIDES:
        for clock in c.CLOCKS:
            text, record = load(directory, data, report, n, clock)
            cases[c.key(n, clock, 192)] = history(text, record, n, clock)
        coarse = cases[c.key(n, 192, 192)]["rows"][-1]
        fine = cases[c.key(n, 384, 192)]["rows"][2*coarse["step"]-1]
        require(coarse["a"] == fine["a"] and 2*coarse["step"] == fine["step"], "matched clock")
        pairs[str(n)] = dict(coarse=coarse, fine=fine)
    require(set(cases) == set(report["cases"]), "missing history")
    return dict(cases=cases, matched=pairs, stop_sha256=sha256(body).hexdigest())


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
