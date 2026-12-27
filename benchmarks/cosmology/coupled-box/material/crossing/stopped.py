#!/usr/bin/env python3
"""Audit the unreleased final group, preserving the failed process and its last full state."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys

import crossing as c
from crossing import m, require, stream


HERE = Path(__file__).resolve().parent
ERROR = 'Error: "material Picard solve failed to converge in 32 iterations"'
FAILED = "stream-64-192-192"
LAST = 172


def partial(body, job, binary, earlier):
    require(job["return_code"] == 1 and job["name"] == "om26-xms27r192-stream-64-192-192.1"
            and job["inputs"] == {"solver": binary} and job["compression"] == "gzip"
            and job["args"] == ["timeout", "1800", "./solver", "stream", "64", "192", "192"]
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["resources"][:2] == ["x86_64", "1"] and job["resources"][-1] == "2147483648"
            and job["trailing_lfs_removed"] == 0, "unexpected failed receipt")
    require(sha256(body).hexdigest() == job["archived_sha256"], "failed archive digest")
    raw = gzip.decompress(body)
    require(sha256(raw).hexdigest() == job["output_sha256"], "failed output digest")
    tag, prefix = c.split(earlier, 64, 192, 128)
    head, _, rows = raw.partition(b"\n")
    require(head == b"STREAM_V1 64 192 192 "+tag and rows.startswith(prefix+b"STEP 129 ")
            and raw.endswith(b"\n"+ERROR.encode()+b"\n") and b"\nEND " not in raw,
            "changed prefix or termination")
    return raw, sha256(prefix).hexdigest()


def audit_prefix(raw):
    """Read the actual advertised length and terminal error. Do not synthesize an END."""
    reader = m.Reader(raw.decode("ascii"))
    m.check(reader.row("STREAM_V1 64 192 192", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [reader.row(f"INITIAL {i}", 6) for i in range(64)]
    start = reader.state(0, 64)
    m.initial(labels, start)
    m.check((start.a,), (m.A0,), "initial epoch")
    last = start
    states, steps = [stream.boundary(start, start)], []
    for j in range(1, LAST+1):
        info = m.Step(*reader.row(f"STEP {j}", 13))
        m.check(info[:5], m.factors(j, 192), "clock")
        loads = [m.Load(*reader.row(f"LOAD {i}", 4)) for i in range(64)]
        new = reader.state(j, 64)
        states.append(stream.boundary(new, start))
        steps.append(stream.advance(last, new, states[-2], states[-1], info, loads))
        last = new
    require(next(reader.lines, None) == ERROR and next(reader.lines, None) is None,
            "unexpected loss of last state or extra output")
    balance = stream.summarize(64, 192, 192, states, steps, last)
    balance["accepted_records_verified"] = balance.pop("passed")
    return dict(balance=balance, accepted=LAST, stopped_at=LAST+1, error=ERROR, completed=False,
                closing_iterations=[s["iterations"] for s in steps[-12:]])


def review():
    directory = HERE/"rows"
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=c.unique)
    binary = c.inventory(meta, (p.name for p in directory.glob("stream-*")), 192)
    prior = (HERE/"through-128.json").read_bytes()
    old = json.loads(prior, object_pairs_hook=c.unique)
    require(old["passed"] and old["through"] == 128 and old["binary"] == binary
            and old["revision"] == meta["revision"], "unreleased earlier group")
    cases = {}
    for n in m.SIDES:
        for clock in c.CLOCKS:
            name, prev = c.key(n, clock, 192), c.key(n, clock, 128)
            job, previous = (meta["runs"][k] for k in (name, prev))
            require(all(old["cases"][prev][k] == previous[k] for k in
                        ("archived_sha256", "output_sha256")), "changed earlier receipt")
            short = c.packet((directory/(prev+".txt.gz")).read_bytes(), previous, binary, n, clock, 128)
            body = (directory/(name+".txt.gz")).read_bytes()
            if name == FAILED:
                raw, prefix = partial(body, job, binary, short)
                case = audit_prefix(raw)
            else:
                raw = c.packet(body, job, binary, n, clock, 192)
                prefix = c.prefix(short, raw, n, clock, 128, 192)
                case, _ = c.case(raw, n, clock, 192)
                case.update(completed=True, accepted=clock)
            cases[name] = dict(case, prefix_sha256=prefix, output_sha256=job["output_sha256"],
                               archived_sha256=job["archived_sha256"], return_code=job["return_code"])
    require(sum(record["completed"] for record in cases.values()) == 5, "changed process results")
    return dict(passed=False, requested=192, last_release=128, failed=FAILED, binary=binary,
                revision=meta["revision"], prior_sha256=sha256(prior).hexdigest(), cases=cases)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
    sys.exit(1)
