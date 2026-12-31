"""Execution cost from the recorded REANA job wall clocks (UTC, no queue)."""
from datetime import datetime
import json
from pathlib import Path

HERE = Path(__file__).resolve().parents[2]
MIDDLE = HERE.parents[4]/"tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46"


def read(base, part):
    return json.loads((base/part/"provenance.json").read_bytes())["runs"]


def cost(runs):
    def time(s):
        return datetime.strptime(s, "%a %b %d %I:%M:%S %p UTC %Y")

    elapsed = {}
    for job in runs:
        if job["cpu"] != 8 or job["memory"] != "20Gi" or job["return_code"] != 0:
            raise ValueError("unexpected resources or return status")
        elapsed[job["name"]] = int((time(job["end"])-time(job["start"])).total_seconds())
    if min(elapsed.values()) <= 0 or len(elapsed) != len(runs):
        raise ValueError("invalid job durations or duplicate workflow")
    return dict(seconds=elapsed, max_hours=max(elapsed.values())/3600,
                workflow_hours=sum(elapsed.values())/3600, requested_core_hours=sum(elapsed.values())/450)


def matrix(part):
    runs = list(read(HERE, part).values())
    if part != "late":
        runs.extend(v for k, v in read(MIDDLE, part).items() if k in ("coarse", "fine", "local", "joint"))
    return runs


if __name__ == "__main__":
    result = {}
    for stage in ("early", "late", "full"):
        runs = matrix(stage)
        result[stage] = dict(eps020=cost([v for v in runs if "eps020-" in v["name"]]),
                             available=cost(runs))
    print(json.dumps(result, sort_keys=True, indent=2))
