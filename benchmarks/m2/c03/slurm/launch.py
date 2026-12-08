"""Submit the frozen C03 matrix rows of one phase on Newton (run as the job owner).

    python3 launch.py CAMPAIGN phase1|phase2 [--dry-run]

Phase 1 is every staging, ladder and boost row; phase 2 is the four 64^3
accuracy rows, filtered by the stop decision in reviews/phase1.json: nothing
starts unless both staging margins passed, and a fixture starts only if its own
staging runs passed their physical checks. Threads and memory come from
freeze_v1.json. A row whose
estimated wall time exceeds 10 hours runs as a self-chaining chain of segments
of about 8 hours each. Each segment gets one spare step for a shorter final
step, and a time limit of twice its estimate plus 30 minutes.
"""

import argparse
import json
import math
from pathlib import Path
import subprocess


def plan(row):
    segments = max(1, round(row["estimated_wall_hours"] / 8)) if row["estimated_wall_hours"] > 10 else 1
    steps = math.ceil(row["cap_count"] / segments) + 1
    hours = row["estimated_wall_hours"] / segments
    minutes = max(60, math.ceil(120 * hours + 30))
    return dict(segments=segments, steps=steps, time=f"{minutes // 60:02d}:{minutes % 60:02d}:00")


def phase_rows(freeze, phase):
    rows = freeze["matrix"]
    if phase == "phase2":
        return [row for row in rows if row["role"] == "accuracy"]
    return [row for row in rows if row["role"] != "accuracy"]


def allowed_phase2(rows, decision):
    """Apply the Phase 1 stop decision: margins gate everything, physics gates each fixture."""
    assert decision["schema"] == "openmhd-c03-phase1-review-v1", "a Phase 1 review"
    if not decision["staging_margins_passed"]:
        return [], [row["id"] for row in rows]
    tags = {"periodic-blast-v1": "blast", "periodic-orszag-tang-v1": "vortex"}
    allowed = [row for row in rows if decision["phase2_may_start"][tags[row["fixture"]]] is True]
    return allowed, [row["id"] for row in rows if row not in allowed]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("phase", choices=("phase1", "phase2"))
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    campaign = args.campaign.resolve()
    source = campaign / "source"
    freeze = json.loads((source / "benchmarks/m2/c03/freeze_v1.json").read_text())
    rows = phase_rows(freeze, args.phase)
    assert len(rows) == (24 if args.phase == "phase1" else 4), "the frozen phase size"
    stopped = []
    if args.phase == "phase2":
        rows, stopped = allowed_phase2(rows, json.loads((campaign / "reviews" / "phase1.json").read_text()))
        print("stopped by the Phase 1 stop rules:", stopped or "none")
    record = campaign / f"launch-{args.phase}.json"
    assert args.dry_run or not record.exists(), "phase already launched"
    (campaign / "logs").mkdir(exist_ok=True)
    submitted = []
    for row in rows:
        schedule = plan(row)
        command = ["sbatch", "--parsable", f"--job-name=openmhd-c03-{row['id']}", "--partition=pilot",
                   "--nodes=1", "--ntasks=1", f"--cpus-per-task={row['threads']}", f"--mem={row['memory']}",
                   f"--time={schedule['time']}", f"--output={campaign}/logs/%x-%j.out",
                   f"--error={campaign}/logs/%x-%j.err", str(source / "benchmarks/m2/c03/slurm/run.sbatch"),
                   str(campaign), row["id"], str(schedule["steps"]), schedule["time"]]
        job = "dry-run" if args.dry_run else subprocess.run(command, check=True, capture_output=True,
                                                             text=True).stdout.strip()
        submitted.append(dict(id=row["id"], job=job, command=command, **schedule))
        print(row["id"], job, schedule)
    if not args.dry_run:
        record.write_text(json.dumps(dict(phase=args.phase, rows=submitted, stopped=stopped), indent=2,
                                     sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
