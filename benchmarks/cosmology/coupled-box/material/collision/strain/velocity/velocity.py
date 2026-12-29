"""Replay the strain collisions whose closing speeds come from the velocities."""
import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import strain_collision as s
from strain_collision import load, measure, changes, original, require

VERB, HEADER = "strain-velocity-collision", "STRAIN_VELOCITY_COLLISION_V1"
GROUP = "svc29r"
STOPPED = "collision-256-16"
TRIAL = re.compile(r"TRIAL (\d+) (\S+) (\d+)")


def summary(case):
    """The earlier measurements together with both front speeds."""
    speed = case["front"]["speed"]
    return dict(s.metrics(case), **{side+"_speed": speed[side]["outward"] for side in ("left", "right")})


def packet(data, job, binary, n, rate):
    """Check the new command and header, then present the old ones to the unchanged reader."""
    args = ["timeout", "1800", "./solver", VERB, str(n), str(rate)]
    require(job["args"] == args, "command")
    text = original.packet(data, dict(job, args=[*args[:3], "strain-collision", *args[4:]]),
                           binary, n, rate, strain=True)
    require(text.startswith(f"{HEADER} {n} {rate} {n*rate}\n"), "header")
    return "STRAIN_COLLISION_V1"+text[len(HEADER):]


def stop(text):
    """Return the trials that the old mode prints when its iteration stops."""
    head, found, tail = text.partition('Error: "collision Picard iteration failed to converge\\n')
    require(found and tail.endswith('\\n"\n'), "no recorded stop")
    lines = head.splitlines()
    require(lines[0] == "STRAIN_COLLISION_V1 256 16 4096", "stopped header")
    accepted = [int(line.split()[1]) for line in lines if line.startswith("STEP ")]
    require(accepted == list(range(1, len(accepted)+1)), "accepted steps")
    trials = []
    for k, line in enumerate(tail[:-4].split("\\n"), 1):
        match = TRIAL.fullmatch(line)
        require(match and int(match[1]) == k, "trial order")
        trials.append(dict(change=float(match[2]), node=int(match[3])))
    require(len(trials) == 32 and all(t["change"] > 5e-13 for t in trials), "trial count")
    return dict(step=len(accepted)+1, trials=trials)


def review(directory):
    old = load(HERE.parent/"stopped.json")
    meta = load(directory/"provenance.json")
    binary = original.inventory(meta, (p.name for p in directory.glob("*.txt.gz")))
    require(meta["runs"].keys() == original.CASES.keys(), "collision identity")
    baseline = load(HERE.parent.parent/"results.json", s.RESULTS)
    local = load(HERE.parent.parent/"rows"/"provenance.json", s.RECEIPTS)
    cases, against_local, against_old = {}, {}, {}
    for key, (n, rate) in original.CASES.items():
        job = meta["runs"][key]
        require(job["group"] == GROUP and job["name"] == f"om26-{GROUP}-{key}.1", "workflow")
        case = measure(packet((directory/(key+".txt.gz")).read_bytes(), job, binary, n, rate),
                       n, rate, strain=True)
        cases[key] = dict(case, archived_sha256=job["archived_sha256"],
                          output_sha256=job["output_sha256"])
        raw = (HERE.parent.parent/"rows"/(key+".txt.gz")).read_bytes()
        base = measure(original.packet(raw, local["runs"][key], baseline["binary"], n, rate),
                       n, rate, strain=False)
        against_local[key] = changes(summary(base), summary(case))
        if key != STOPPED:
            against_old[key] = changes(summary(old["cases"][key]), summary(case))
    trend = original.diagnostics(cases)
    for axis in ("grid_changes", "clock_changes"):
        for row in trend[axis].values():
            row["metric_changes"] = changes(summary(cases[row["coarse"]]), summary(cases[row["fine"]]))
    largest = max(abs(v) for row in against_old.values() for v in row.values())
    return dict(revision=meta["revision"], binary=binary, cases=cases, minus_local=against_local,
                minus_positions=against_old, largest_change_from_positions=largest,
                rounding_only=largest <= 1e-6, exact_log_k_change=s.LOG_K,
                exact_variation=s.VARIATION, **trend, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=1, sort_keys=True, allow_nan=False))
