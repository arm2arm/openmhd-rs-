
from fractions import Fraction
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import fourier_cell
import initial_geometry
from evolution_inputs import catalog_rows
from review_checkpoint_window import (
    event_stage_pair, measure_snapshot, previous_state, read_checkpoint, read_interval,
    read_schedule, snapshot_bytes, verify_ledger,
)
from review_evolution import RawLines, SnapshotMeasurement, initial_scales
from review_initial import require

root, output, arm = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
def read(path):
    return json.loads((root / path).read_bytes())
def sha(body):
    return hashlib.sha256(body).hexdigest()

cpus = sorted(os.sched_getaffinity(0))[:2]
require(len(cpus) == 2, "two available CPUs for the matched replay")
os.sched_setaffinity(0, set(cpus))
native = read("output/result.json")
receipt = read("output/verified.json")
case = native["case"]
n, level = case["n"], case["event_level"]
require(case == read("input/case.json") and case["wave"] == "standing" and case["window"] == 4
        and (n, level) == (8, 8) and native["workflow"] == receipt["workflow"] == "slurm/492"
        and receipt["passed"] is True, "archived independently reviewed fourth standing window")
prior = read("input/parent-review.json")
parent = read_checkpoint((root / "input/parent.bin").read_bytes(), case)
origin, velocity = {}, {}
for row, point, speed in catalog_rows((root / "input/catalog.txt").read_bytes(), n):
    owner = row.split()[1].decode("ascii")
    origin[owner] = tuple(map(Fraction, point))
    velocity[owner] = tuple(Fraction(float(value)) for value in speed.split())
points = {k: tuple(map(Fraction, value[0])) for k,value in parent["owners"].items()}
winding = {k: value[1] for k,value in parent["owners"].items()}
baseline = previous_state(parent, prior, case)
scales = initial_scales(baseline)
with gzip.open(root / "output/stdout.gz", "rb") as source:
    stream = RawLines(source)
    require(stream.line().startswith(b"m2c-oblique-metric-event-checkpoint-v1 "), "native trace header")
    before = snapshot_bytes(stream, 0, len(origin), parent["time"])
    schedule = read_schedule(stream, case, origin, parent["time"], parent["sha256"])
    last, physical_time, dt, elapsed = read_interval(stream.line().split(), schedule, level, 0)
    stages = event_stage_pair([stream.line().split(), stream.line().split()])
    rows = [stream.line().split() for _ in range(stages["corrector"]["faces"])]
    after = snapshot_bytes(stream, 1, len(origin), physical_time)
    prefix = dict(bytes=stream.size, sha256=stream.hash.hexdigest())

bounds_digest = hashlib.sha256()
row_digest = hashlib.sha256()
original = SnapshotMeasurement.add_cell
counts = [0]
def capture_bounds(measurement, cell, cell_winding, expected):
    counts[0] += 1
    row_digest.update(json.dumps(cell, sort_keys=True, separators=(',', ':'), allow_nan=False).encode() + b'\n')
    bounds_digest.update(json.dumps([measurement.step, cell["id"], cell["harmonic_bounds"]],
                                    separators=(",", ":"), allow_nan=False).encode("ascii") + b"\n")
    return original(measurement, cell, cell_winding, expected)
SnapshotMeasurement.add_cell = capture_bounds
t0 = time.perf_counter()
a, areas0, _, _ = measure_snapshot(before, origin, velocity, 0, parent["time"], 1, 2, baseline, scales,
                                   n=n, anchor=(points, winding, Fraction(0)))
b, areas1, _, _ = measure_snapshot(after, origin, velocity, 1, physical_time, 1, 2, baseline, scales,
                                   n=n, anchor=(points, winding, elapsed))
wanted = tuple(schedule["required"].get(t, set()) for t in (0, last))
ledger = verify_ledger(rows, before, after, (areas0, areas1), dt, scales, stages, b, wanted)
seconds = time.perf_counter() - t0
require(counts[0] == 2*n**3, "bounds captured for all cells of both snapshots")
record = dict(workflow=receipt["workflow"], parent_sha256=parent["sha256"], raw_prefix=prefix, first_tick=0,
              last_tick=last, snapshots=[a,b], complete_faces=[sorted(areas.items()) for areas in (areas0,areas1)],
              ledger=ledger, harmonic_bound_cells=counts[0], harmonic_bounds_sha256=bounds_digest.hexdigest())
body = json.dumps(record, sort_keys=True, indent=2, allow_nan=False).encode() + b"\n"
with output.open("xb") as stream:
    stream.write(body)
print(json.dumps(dict(arm=arm, workers=2, cpu_affinity=cpus, seconds=seconds, input=prefix,
                      result_sha256=sha(body), rounded_bound_cells=counts[0], rows_sha256=row_digest.hexdigest(),
                      sources={m.__name__ + ".py": sha(Path(m.__file__).read_bytes())
                               for m in (fourier_cell, initial_geometry)}), sort_keys=True), flush=True)
