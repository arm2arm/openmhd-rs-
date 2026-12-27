#!/usr/bin/env python3
"""Replay existing front decisions and compare their compression and entropy ranges."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
SHEET = HERE.parent
GAS = SHEET.parent/"collision"
sys.path[:0] = [str(SHEET), str(SHEET.parent), str(GAS)]
import collision
import crossing
import entropy_jump
import front
import material as m
import profiles
from material import require


def summary(track, reversal=None):
    counts = {name: Counter() for name, _ in front.SIDES}
    after = {name: Counter() for name, _ in front.SIDES}
    segments = {name: [] for name, _ in front.SIDES}
    observations, both = [], []
    for row in track:
        j = row["step"]
        current = dict(step=j)
        for side, sign in front.SIDES:
            site = row[side]
            why = site["reason"]
            result = entropy_jump.check(site) if why == "possible" else None
            reason = result["status"] if result else why
            require(reason != "density_disjoint", "inconsistent original density verdict")
            current[side] = dict(original=why, reason=reason, check=result)
            counts[side][reason] += 1
            if reversal is not None and row["a"] >= reversal:
                after[side][reason] += 1
            face, x = site["face"], site["x"]
            seq = segments[side]
            if not seq or seq[-1]["face"] != face:
                seq.append(dict(face=face, first=j, first_x=x))
            distance = sign*(x-seq[-1]["first_x"]) if x is not None else None
            seq[-1].update(last=j, last_x=x, outward_change=distance)
        if all(current[s]["reason"] == "overlap" for s, _ in front.SIDES):
            both.append(j)
        observations.append(current)
    return dict(frames=len(track), counts=counts, after_reversal=after if reversal is not None else None,
                simultaneous_steps=both, segments=segments, measurements=observations)


def expanding_states(raw, n, clock, end):
    """Read the recorded states. The full balance reconstruction is in stream.py."""
    reader = m.Reader(raw.decode("ascii"))
    steps = clock*end//192
    m.check(reader.row(f"STREAM_V1 {n} {clock} {steps}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [reader.row(f"INITIAL {i}", 6) for i in range(n)]
    states = [reader.state(0, n)]
    m.initial(labels, states[0])
    for j in range(1, steps+1):
        m.check(reader.row(f"STEP {j}", 13)[:5], m.factors(j, clock), "clock")
        for i in range(n):
            reader.row(f"LOAD {i}", 4)
        states.append(reader.state(j, n))
    reader.row(f"END {steps}", 0)
    require(next(reader.lines, None) is None, "trailing data")
    return states


def expanding(end):
    rows = SHEET/"rows"
    meta = json.loads((rows/"provenance.json").read_bytes(), object_pairs_hook=crossing.unique)
    binary = crossing.inventory(meta, (p.name for p in rows.glob("stream-*")), end)
    body = (SHEET/f"through-{end}.json").read_bytes()
    saved = json.loads(body, object_pairs_hook=crossing.unique)
    require(saved["through"] == end and saved["passed"] and saved["binary"] == binary
            and saved["revision"] == meta["revision"], "unreleased endpoint")
    cases = {}
    for n in m.SIDES:
        for clock in crossing.CLOCKS:
            name = crossing.key(n, clock, end)
            job, old = meta["runs"][name], saved["cases"][name]
            require(old["balance"]["passed"] and all(old[k] == job[k] for k in
                    ("output_sha256", "archived_sha256")), name+" receipt")
            packed = (rows/(name+".txt.gz")).read_bytes()
            raw = crossing.packet(packed, job, binary, n, clock, end)
            states = expanding_states(raw, n, clock, end)
            prior = profiles.measure(states, n, clock, end)
            require(prior["screen"] == old["profiles"]["screen"]
                    and prior["reversal_a"] == old["profiles"]["reversal_a"], name+" changed screen")
            track = []
            for item in prior["screen"]["track"]:
                j = item["step"]
                cells = profiles.layers(states[j].gas)
                record = dict(step=j, a=item["a"])
                for side, sign in front.SIDES:
                    candidate = profiles.candidate(cells, sign)
                    require({k: candidate[k] for k in profiles.RETAIN if k in candidate} == item[side],
                            name+" candidate")
                    record[side] = candidate
                track.append(record)
            require(len(track) == clock*end//192-prior["pre_fold"]["step"], name+" missing frames")
            cases[name] = summary(track, prior["reversal_a"])
    return dict(decision_sha256=sha256(body).hexdigest(), cases=cases)


def isolated():
    body = (GAS/"results.json").read_bytes()
    old = json.loads(body, object_pairs_hook=collision.unique)
    rebuilt = collision.review(GAS/"rows")
    require(old["passed"] and rebuilt["passed"] and old["binary"] == rebuilt["binary"]
            and old["revision"] == rebuilt["revision"] and old["cases"].keys() == rebuilt["cases"].keys(),
            "control release")
    cases = {}
    for name, case in rebuilt["cases"].items():
        prior = old["cases"][name]
        require(case["front"] == prior["front"] and case["output_sha256"] == prior["output_sha256"]
                and case["archived_sha256"] == prior["archived_sha256"], name+" control replay")
        cases[name] = summary(case["front"]["track"])
    return dict(decision_sha256=sha256(body).hexdigest(), cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--end", type=int, choices=(128, 192), required=True)
    args = parser.parse_args()
    print(json.dumps(dict(end=args.end, isolated=isolated(), expanding=expanding(args.end)),
                     sort_keys=True, indent=2, allow_nan=False))
