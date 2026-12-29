"""Audit the new END=192 gas trial solver with the original strain oracle."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2] / "coupled-box/material/crossing"
sys.path.insert(0, str(BASE / "strain"))
import strain as s
import fast
from strain import m, paired, r, replay, require


def read_case(folder, jobs, n, clock):
    key = f"mix-{n}-{clock}"
    raw = (folder/(key+".txt")).read_bytes()
    require(raw.startswith(b"MIXED_V1 ") and sha256(raw).hexdigest() == jobs[key]["output_sha256"],
            "unrecognized output "+key)
    head, body = raw.split(b"\n", 1)
    tag, count, rate, steps, rest = head.split(b" ", 4)
    require((tag, int(count), int(rate), int(steps)) == (b"MIXED_V1", n, clock, clock), "header")
    previous = json.loads((BASE/"strain/rows/provenance.json").read_bytes())["runs"]
    hashes = {}
    for end in (98, 128):
        stop = clock*end//192
        cut = body.index(f"\nSTEP {stop+1} ".encode())+1
        prefix = (f"STRAIN_V1 {n} {clock} {stop} ".encode()+rest+b"\n"+
                  body[:cut]+f"END {stop}\n".encode())
        digest = sha256(prefix).hexdigest()
        require(previous[s.key(n, clock, end)]["output_sha256"] == digest, "changed prefix")
        hashes[end] = digest
    return b"STREAM_V1"+raw[len(b"MIXED_V1"):], hashes


def summary(data):
    screen = data["profiles"]["screen"]
    data["profiles"]["screen"] = {k: screen[k] for k in
                                 ("frames", "counts", "after_reversal", "simultaneous_steps")}
    data["first_separated"] = {
        side: next((row["a"] for row in screen["track"]
                    if row[side]["joint"] != "no_separated_flanks"), None)
        for side, _ in r.front.SIDES}
    return data


def review(folder, baseline):
    jobs = json.loads((HERE/"provenance.json").read_bytes())["runs"]
    old = baseline.read_bytes()
    pin = json.loads((BASE/"relaxed/rows/provenance.json").read_bytes())["runs"]["relaxed-64-384-192"]
    require(sha256(old).hexdigest() == pin["output_sha256"], "changed physical intervals")
    states = {64: s.series(old, "relaxed", 64, 384, 192)}
    profiles = {64: r.measure(states[64], 384)}
    results = {}
    scalar = m.field
    with replay.evaluator(fast.field):
        for n, clock in s.cases(192):
            raw, prefixes = read_case(folder, jobs, n, clock)
            item, new = s.audit(raw, n, clock, 192, scalar)
            item["prefix_sha256"] = prefixes
            if (n, clock) == (128, 384):
                line = next(row for row in raw.splitlines() if row.startswith(b"STEP 346 "))
                item["previous_stop"] = dict(step=346, iterations=int(line.split()[7]),
                                             undamped_change=float(line.split()[8]))
            results[f"{n}-{clock}"] = item
            if n == 64:
                coarse = new
            else:
                states[clock], profiles[clock] = new, item["profiles"]
    common = paired.common(states, profiles, 192)
    grid = replay.paired(coarse, states[384], 1)
    time = replay.paired(states[384], states[768], 2)
    for result in (grid, time):
        del result["final_signed"]
    return dict(cases={k: summary(item) for k, item in results.items()},
                common={k: v["groups"] for k, v in common["summaries"].items()},
                grid=grid, time=time, reference_sha256=pin["output_sha256"])


if __name__ == "__main__":
    print(json.dumps(review(*map(Path, sys.argv[1:])), indent=1, allow_nan=False))
