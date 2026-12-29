#!/usr/bin/env python3
"""Audit the last group, in which one run used up its trials. The group stays failed."""
from fractions import Fraction
import gzip
from hashlib import sha256
import json
import re
import sys

import strain as s
from strain import HERE, c, m, paired, r, replay, require, widths

FAILED, CASE = "strain-128-384-192", (128, 384, 192)
ERROR = b'Error: "material Picard solve failed to converge in 32 iterations\\n'
TRIAL = re.compile(r"TRIAL (\d+) (\S+)")


def partial(packed, job, binary):
    """Close the record after the last accepted step, so that the shared reader can check it."""
    require(job["return_code"] == 1 and job["inputs"] == {"solver": binary}
            and job["args"] == ["timeout", "1800", "./solver", "strain", "128", "384", "192"]
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi", "failed receipt")
    raw = gzip.decompress(packed)
    require(sha256(packed).hexdigest() == job["archived_sha256"]
            and sha256(raw).hexdigest() == job["output_sha256"], "failed digest")
    head = s.TAG+b" 128 384 384 "
    body, found, tail = raw.partition(ERROR)
    require(raw.startswith(head) and found and body.endswith(b"\n") and tail.endswith(b'\\n"\n'), "stop record")
    trials = []
    for k, line in enumerate(tail[:-4].decode("ascii").split("\\n"), 1):
        match = TRIAL.fullmatch(line)
        require(match and int(match[1]) == k, "trial order")
        trials.append(float(match[2]))
    require(len(trials) == 32 and min(trials) > 5e-13, "trial count")
    last = int(re.findall(rb"^STEP (\d+) ", body, re.M)[-1])
    closed = b"STREAM_V1 128 384 %d " % last+body[len(head):]+b"END %d\n" % last
    return closed, last, trials


def review(directory):
    import fast
    meta, _ = replay.read(directory/"provenance.json")
    binary = s.inventory(meta, (p.name for p in directory.glob("strain-*")), 192)
    previous = None
    for end in (98, 128):
        report, digest = replay.read(HERE/f"through-{end}.json")
        s.prior(report, meta, end, previous)
        previous = digest
    body, last, trials = partial((directory/(FAILED+".txt.gz")).read_bytes(), meta["runs"][FAILED], binary)
    until = Fraction(last, 2)
    states, tracks, results, local, scalar = {}, {}, {}, {}, m.field
    with replay.evaluator(fast.field):
        for n, clock in s.cases(192):
            name = s.key(n, clock, 192)
            smooth, old = s.references(n, clock, 192)
            if name == FAILED:
                short = s.packet((directory/f"strain-{n}-{clock}-128.txt.gz").read_bytes(),
                                 meta["runs"][f"strain-{n}-{clock}-128"], binary, n, clock, 128)
                start = c.opening(smooth, body, n, clock, until)
                prefixes = {"128": c.prefix(short, body, n, clock, 128, until)}
                item, new = s.audit(body, n, clock, until, scalar)
                item.update(end=192, passed=False)
            else:
                raw, start, prefixes = s.release(directory, meta, binary, n, clock, 192, smooth)
                item, new = s.audit(raw, n, clock, 192, scalar)
            job = meta["runs"][name]
            results[name] = dict(item, initial_sha256=start, prefix_sha256=prefixes,
                                 archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"])
            # Compare with the local law at the same last epoch.
            old = old[:len(new)]
            screen = r.measure(old, clock)
            local[name] = dict(final=screen["final"], oscillation=s.oscillation(old[-1]),
                               counts=screen["screen"]["counts"], reversal_a=screen["reversal_a"])
            if n == 64:
                states[64] = old[:last+1]
                tracks[64] = {row["step"]: row for row in screen["screen"]["track"]}
                coarse = new[:last+1]
            else:
                states[clock] = new[:last*clock//384+1]
                tracks[clock] = {row["step"]: row for row in item["profiles"]["screen"]["track"]}
    rows = [widths.row_at(j, side, sign, states, tracks)
            for j, state in enumerate(states[64]) if state.a > .4 for side, sign in r.front.SIDES]
    shared = {side: widths.summarize([x for x in rows if x["side"] == side])["groups"]
              for side, _ in r.front.SIDES}
    return dict(through=192, binary=binary, revision=meta["revision"], prior_sha256=previous,
                failed=FAILED, accepted=last, accepted_a=states[384][-1].a, trials=trials, cases=results,
                local=local, grid=replay.paired(coarse, states[384], 1),
                time=replay.paired(states[384], states[768], 2), physical_intervals=shared, passed=False)


if __name__ == "__main__":
    print(json.dumps(review(HERE/"rows"), sort_keys=True, allow_nan=False, separators=(",", ":")))
    sys.exit(1)
