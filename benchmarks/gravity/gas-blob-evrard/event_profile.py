#!/usr/bin/env python3
"""Compare the timed event replay with the immutable measured pilot prefix."""
import hashlib
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REG = json.loads((HERE / "event-profile.json").read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_case(directory, case):
    path = directory / "stdout.txt"
    metadata = json.loads((directory / "run.json").read_text())
    if (metadata["case"] != case or metadata["stdout_sha256"] != sha(path)
            or metadata["stderr_sha256"] != sha(directory / "stderr.txt")
            or metadata["event_profile_sha256"] != sha(HERE / "event-profile.json")):
        raise ValueError("Wrong REANA case or output digest")
    lines = path.read_text().splitlines()
    def tag(name):
        return [line for line in lines if line.startswith(name+" ")]
    complete = tag("complete")
    return dict(binary=metadata["binary_sha256"], elapsed=metadata["elapsed_seconds"],
                completed=(metadata["returncode"] == 0 and bool(complete)
                           and float(complete[0].split()[2]) == REG["end_time"]),
                actual_team=tag("team"), plan=tag("plan_fingerprint"),
                steps=tag("step_fingerprint"), phase=tag("event_profile"), lines=lines)


def states(lines):
    last_frame = -1
    selected = []
    for line in lines:
        if line.startswith("frame "):
            last_frame = int(line.split()[1])
            selected.append(line)
        elif line.startswith(("parameters ", "budget ", "cell ", "topology ")):
            selected.append(line)
        if last_frame == REG["last_frame"] and line.startswith("cell 99 "):
            break
    return selected


def phases(case):
    if not case["phase"]:
        return None
    one, = case["phase"]
    _, steps, tessellation, operators, heun = one.split()
    return dict(steps=int(steps), tessellation=float(tessellation),
                operators=float(operators), heun_and_ledger=float(heun))


def main():
    before, after = map(Path, sys.argv[1:])
    retained = HERE / REG["retained_archive"]
    if sha(retained) != REG["retained_archive_sha256"]:
        raise ValueError("Retained archived states changed")
    baseline = read_case(before, "profile-baseline")
    indexed = read_case(after, "profile-indexed")
    old, new = map(phases, (baseline, indexed))
    kinetics = before / "stderr.txt", after / "stderr.txt"
    macro_times = []
    plan_times = []
    for path in kinetics:
        stderr = path.read_text().splitlines()
        lines = [line.split() for line in stderr
                 if line.startswith(("accepted macro 6 ", "accepted macro 7 "))]
        macro_times.append(float(lines[1][5])-float(lines[0][5]) if len(lines) == 2 else None)
        planned = [float(line.split()[-2]) for line in stderr if line.startswith("event plan at ")]
        plan_times.append(planned[0] if len(planned) == 1 else None)
    a, b = macro_times
    gates = dict(both_completed=baseline["completed"] and indexed["completed"],
                 same_binary=baseline["binary"] == indexed["binary"],
                 teams=baseline["actual_team"] == indexed["actual_team"] == [f"team {REG['compute_cpus']}"],
                 baseline_matches_archive=states(baseline["lines"]) == states(retained.read_text().splitlines()),
                 matching_states=states(baseline["lines"]) == states(indexed["lines"]),
                 same_plan=len(baseline["plan"]) == 1 and baseline["plan"] == indexed["plan"],
                 same_steps=len(baseline["steps"]) == REG["event_microsteps"] and baseline["steps"] == indexed["steps"],
                 event_runtime_gain=a is not None and b is not None and b <= a*REG["max_event_time_ratio"])
    result = dict(gates=gates, passed=all(gates.values()), archive_sha256=sha(retained),
                  baseline_macro_seconds=a, indexed_macro_seconds=b,
                  baseline_elapsed_seconds=baseline["elapsed"], indexed_elapsed_seconds=indexed["elapsed"],
                  baseline_planning_seconds=plan_times[0], indexed_planning_seconds=plan_times[1],
                  baseline_phase_seconds=old, indexed_phase_seconds=new,
                  pilot_qualification="open")
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
