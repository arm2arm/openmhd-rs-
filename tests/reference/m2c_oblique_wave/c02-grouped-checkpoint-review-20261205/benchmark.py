"""Replay distinct archived standing states at one exactly shared geometry."""

import argparse
from dataclasses import replace
from fractions import Fraction
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import statistics
import time

from checkpoint_pair_data import file_pin
from evolution_inputs import catalog_rows, velocity_words
from review_checkpoint_window import previous_state, read_checkpoint
from review_evolution import initial_scales
from review_initial import number, require
import review_metric_event_window as candidate
from slurm_checkpoint_window_pair import reviewed_window


def original(path):
    spec = importlib.util.spec_from_file_location("original_metric_event_review", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def selected_snapshot(root, run, tick):
    _, native, review, pin = reviewed_window(root, run)
    directory = root / run["directory"]
    path = directory / "output/stdout.gz"
    require(file_pin(path) == native["compression"], "original compressed native trace")
    ticks = [ledger["last"] for ledger in review["ledgers"]]
    step = ticks.index(tick) + 1
    clock = review["clock"]
    elapsed = Fraction(clock["duration"]) * Fraction(tick, clock["ticks"])
    physical = float(Fraction(clock["start"]) + elapsed)
    case = native["case"]
    n = case["n"]
    raw_catalog = (directory/"input/catalog.txt").read_bytes()
    require(hashlib.sha256(raw_catalog).hexdigest() == case["catalog_sha256"], "original prescribed catalog")
    origin, velocity = {}, {}
    for row, point, speed in catalog_rows(raw_catalog, n):
        require(speed == velocity_words("deforming", point), "same prescribed trajectory")
        key = row.split()[1].decode("ascii")
        origin[key] = tuple(map(Fraction, point))
        velocity[key] = tuple(Fraction(float(value)) for value in speed.split())
    parent = read_checkpoint((directory/"input/parent.bin").read_bytes(), case)
    prior = json.loads((directory/"input/parent-review.json").read_bytes())
    baseline = previous_state(parent, prior, case)
    require(case["parent_sha256"] == parent["sha256"]
            and baseline == review["initial_gas"] and parent["time"] == clock["start"],
            "same certified parent, clock and physical scales")
    points = {k: tuple(map(Fraction, v[0])) for k, v in parent["owners"].items()}
    windings = {k: v[1] for k, v in parent["owners"].items()}
    with gzip.open(path, "rb") as native_trace:
        for line in native_trace:
            if line.startswith(f"SNAPSHOT {step} ".encode()):
                tag = line.split()
                count, faces = map(int, tag[2:4])
                require(count == n**3 and number(tag[4]) == physical, "actual retained common physical time")
                body = line + b"".join(native_trace.readline() for _ in range(count + 2 * faces + 1))
                require(body.endswith(f"END_SNAPSHOT {step}\n".encode()), "complete selected native snapshot")
                break
        else:
            raise ValueError("the original snapshot is absent")
    item = candidate.SnapshotRequest(body, origin, velocity, step, physical, int(case["wave"] == "standing"),
                                     baseline, initial_scales(baseline), n, (points, windings, elapsed))
    return item, pin


def one_comparison(module, arm, requests, workers):
    rebuilt = 0
    cover = module.PeriodicCover

    def counted(*args, **kwargs):
        nonlocal rebuilt
        rebuilt += 1
        return cover(*args, **kwargs)

    module.PeriodicCover = counted
    try:
        start = time.monotonic()
        if arm == "independent":
            result = [module.measure_snapshot(s.body, s.origin, s.velocity, s.step, s.time, s.parallel,
                      workers, s.baseline, s.scales, n=s.n, anchor=s.anchor) for s in requests]
        else:
            result = module.measure_snapshot_group(requests, workers)
        seconds = time.monotonic() - start
    finally:
        module.PeriodicCover = cover
    body = (json.dumps([(report, sorted(areas.items()), baseline, scales) for report, areas, baseline, scales in result],
                       sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    return body, dict(arm=arm, wall_seconds=seconds, geometry_rebuilds=rebuilt,
                      sha256=hashlib.sha256(body).hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("plan", type=Path)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    runs = json.loads(args.plan.read_bytes())["runs"]
    selected = [selected_snapshot(args.root, run, 4096) for run in runs]
    requests, pins = zip(*selected)
    require(requests[0].time == requests[1].time, "review two states at one common time")
    old = original(Path("original.py"))
    timings = []
    for index, (arm, module) in enumerate((
        ("independent", old), ("joint", candidate), ("joint", candidate), ("independent", old),
    )):
        body, receipt = one_comparison(module, arm, requests, args.workers)
        if index == 0:
            expected = body
        require(body == expected and receipt["geometry_rebuilds"] == (2 if arm == "independent" else 1),
                "byte-identical independent reports, one shared geometry rebuild")
        with Path(f"{index}-{arm}-report.json").open("xb") as stream:
            stream.write(body)
        timings.append(receipt)
    cell_words = [[line.split()[12:24] for line in request.body.splitlines() if line.startswith(b"CELL ")]
                  for request in requests]
    changed_cells = sum(c != f for c, f in zip(*cell_words))
    require(len(cell_words[0]) == len(cell_words[1]) == requests[0].n**3 and changed_cells > 0,
            "distinct evolved per-cell fluid states")

    lines = requests[1].body.splitlines(keepends=True)
    first = next(i for i, body in enumerate(lines) if body.startswith(b"POLYGON "))
    fields = lines[first].split()
    fields[3] = str(-int(fields[3])).encode()
    lines[first] = b" ".join(fields) + b"\n"
    bad = replace(requests[1], body=b"".join(lines))
    try:
        candidate.measure_snapshot_group([requests[0], bad], args.workers)
    except ValueError as exc:
        require(str(exc) == "outward face sign", "modified polygon must reach its independent orientation gate")
    else:
        raise ValueError("shared geometry hid a corrupted native polygon")
    print(json.dumps(dict(jobs=[run["job"] for run in runs], inputs=pins, selected_tick=4096,
        physical_time=requests[0].time, distinct_evolved_cells=changed_cells, changed_orientation_rejected=True,
        identical_reports=True, workers=args.workers, cpu_affinity=list(sorted(os.sched_getaffinity(0))),
        median_seconds={arm:statistics.median(r["wall_seconds"] for r in timings if r["arm"] == arm)
                        for arm in ("independent", "joint")}, timings=timings), sort_keys=True))


if __name__ == "__main__":
    main()
