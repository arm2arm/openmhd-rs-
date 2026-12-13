#!/usr/bin/env python3
"""Verify REANA output hashes and summarize accepted-step wall time."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import statistics

from check import read

PLAN = re.compile(r"event plan at (\S+): (\d+) witnesses, (\d+) rounded clouds, (\S+) s")
MACRO = re.compile(r"accepted macro (\d+) time (\S+), (\S+) s total")
MICRO = re.compile(r"event microsteps (\d+) at (\S+), window (\S+) s")


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def measure(directory):
    run = json.loads((directory / "run.json").read_text())
    out, err = (directory / name for name in ("stdout.txt", "stderr.txt"))
    if sha(out) != run["stdout_sha256"] or sha(err) != run["stderr_sha256"]:
        raise ValueError("Run output hashes do not match")
    case, _, frames, changes, complete = read(out)
    if run["case"] != case:
        raise ValueError("Run and archive disagree about case")
    threads = next((int(line.split()[1]) for line in out.read_text().splitlines()
                    if line.startswith("team ")), 1)
    macros, plans = [], []
    active = None
    prior_elapsed = prior_time = 0.
    for line in err.read_text().splitlines():
        if line.startswith("certifying event path"):
            active = dict(message=line, latest_micro=None)
            plans.append(active)
        elif match := PLAN.fullmatch(line):
            t, n, clouds, wall = match.groups()
            active.update(start=float(t), witnesses=int(n), rounded_clouds=int(clouds),
                          planning_seconds=float(wall))
        elif match := MICRO.fullmatch(line):
            n, t, wall = match.groups()
            active["latest_micro"] = dict(cumulative_steps=int(n), trial_time=float(t),
                                          window_seconds=float(wall))
        elif match := MACRO.fullmatch(line):
            n, t, wall = match.groups()
            n, t, wall = int(n), float(t), float(wall)
            macros.append(dict(number=n, from_time=prior_time, to_time=t, elapsed_total=wall,
                               macro_seconds=wall-prior_elapsed, event=active))
            prior_elapsed, prior_time, active = wall, t, None
    event_times = [m["macro_seconds"] for m in macros[1:] if m["event"]]
    smooth_times = [m["macro_seconds"] for m in macros[1:] if not m["event"]]
    return dict(case=case, code_revision=run["source_revision"], started_utc=run["started_utc"],
                run_elapsed_seconds=run["elapsed_seconds"], child_returncode=run["returncode"],
                actual_team_threads=threads, declared_team_threads=run["threads"],
                accepted_macro_time=prior_time, accepted_archive_time=frames[-1]["time"] if frames else None,
                accepted_macros=macros, certified_event_attempts=plans,
                median_event_macro_seconds=statistics.median(event_times) if event_times else None,
                median_smooth_macro_seconds=statistics.median(smooth_times) if smooth_times else None,
                pilot_throughput_linear_t3_seconds=run["elapsed_seconds"]*3/prior_time if prior_time else None,
                topology_changes=changes, finished_binary_time=complete)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("outputs", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.outputs), indent=2, allow_nan=False))
