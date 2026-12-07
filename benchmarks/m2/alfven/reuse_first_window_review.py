"""Carry forward a measured C02 first-window review after exact physical trace comparison."""

import argparse
from fractions import Fraction
import gzip
import json
from pathlib import Path
from uuid import UUID

from evolution_inputs import catalog_rows, sha
from review_checkpoint_window import (
    PROFILE, SCHEMA, checkpoint_snapshot, read_checkpoint, read_interval, read_schedule, schedule_identity,
)
from review_evolution import RawLines, initial_scales
from review_initial import BUDGET_LIMIT, number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import regular_schedule, snapshot_bytes


ORIGINAL_SCHEMA = "m2c-oblique-metric-event-window-review-v1"
ORIGINAL_PROFILE = b"m2c-oblique-metric-event-window-v1"


class OriginalTrace:
    """Expose the older header and original physical lines to the receipt checker."""

    def __init__(self, source, header):
        self.source = source
        self.header = header

    def readline(self):
        if self.header is not None:
            row, self.header = self.header, None
            return row
        return self.source.line()


def match(stream, native, catalog, checkpoint, original, review, clock):
    case, prior = native["case"], original["case"]
    wave = case["wave"]
    require(review["schema"] == ORIGINAL_SCHEMA and review["passed"] is True and review["whole_C02"] is False
            and review["workflow"] == case["matched_origin"] and review["case"] == prior
            and review["raw_sha256"] == original["stdout_sha256"]
            and original["returncode"] == native["returncode"] == 0
            and original["timed_out"] is native["timed_out"] is False,
            "original independently reviewed physical trace")
    same = ("wave", "n", "threads", "cap_count", "event_level", "mesh", "motion", "catalog_sha256")
    require(all(case[key] == prior[key] for key in same) and wave in ("standing", "travelling")
            and (case["n"], case["threads"], case["cap_count"], case["event_level"]) == (8, 4, 128, 8)
            and (case["mesh"], case["motion"], case["window"], case["parent_sha256"]) == ("regular", "deforming", 1, None)
            and review["intervals"] == 256 and review["compulsory_face_samples"] == 3036
            and sha(catalog) == case["catalog_sha256"], "same original first regular-shear wave")
    args = [wave, "catalog.txt", "4", "128", "8"]
    require(prior["args"] == ["metric-event-window", *args]
            and case["args"] == ["metric-event-checkpoint", *args, "checkpoint.bin"],
            "only the checkpoint invocation differs")

    suffix = f" {wave.capitalize()} 512 4 128 8\n".encode()
    require(stream.line() == PROFILE + suffix, "native selected checkpoint trace header")
    physical = RawLines(OriginalTrace(stream, ORIGINAL_PROFILE + suffix))
    require(physical.line() == ORIGINAL_PROFILE + suffix, "old physical trace header")
    snapshot_bytes(physical, 0, 512, 0.)
    velocity = {row.split()[1].decode(): tuple(map(float, speed.split()))
                for row, _, speed in catalog_rows(catalog, 8)}
    schedule = read_schedule(stream, case, velocity, 0., None)
    old_clock = regular_schedule(clock, 128, 8)
    require(schedule["counts"][8] == 256 and schedule["required"] == old_clock["required"]
            and schedule["bits"] == old_clock["bits"] and schedule["ticks"] == old_clock["ticks"]
            and schedule["duration"] == old_clock["cap"] and schedule["components"] == 3036,
            "same independently measured positive-face witness clock")
    tick = 0
    for step in range(1, 257):
        tick, time, _, _ = read_interval(physical.line().split(), schedule, 8, tick)
        stages = event_stage_pair([physical.line().split(), physical.line().split()])
        for _ in range(stages["corrector"]["faces"]):
            require(physical.line().startswith(b"EVENT_EXCHANGE "), "physical face rate")
        endpoint = snapshot_bytes(physical, step, 512, time)
    footer = physical.line().split()
    require(len(footer) == 4 and footer[:3] == [b"EVENT_WINDOW_END", b"256", str(tick).encode()]
            and tick == schedule["ticks"] and number(footer[3]) == schedule["end"] == review["final"]["time"],
            "same physical terminal step and time")
    saved = read_checkpoint(checkpoint, case)
    require((saved["window"], saved["level"], saved["time"]) == (1, 8, schedule["end"])
            and saved["owners"].keys() == velocity.keys()
            and all(value[2] == velocity[key] for key, value in saved["owners"].items()),
            "checkpoint time, owners and prescribed velocities")
    snapshot_sha256 = checkpoint_snapshot(endpoint, saved)
    baseline = review["initial"]["gas"]
    require(all(abs(a - b) <= BUDGET_LIMIT * scale
                for a, b, scale in zip(saved["initial_gas"], baseline, initial_scales(baseline))),
            "same original independently measured conservation baseline")
    require(stream.line().split() == [b"EVENT_CHECKPOINT", b"1", str(saved["bytes"]).encode(),
            saved["sha256"].encode()], "actual emitted checkpoint footer")
    stream.finish(native)
    physical.finish(original)
    keep = ("initial", "final", "intervals", "compulsory_face_samples", "ledgers", "max_face_exchange_error",
            "max_relative_volume_error", "max_normalized_cell_gas_error")
    return dict({name: review[name] for name in keep}, initial_gas=baseline, snapshot_sha256=snapshot_sha256,
                clock=schedule_identity(schedule), checkpoint={key: value for key, value in saved.items() if key != "owners"},
                parent_sha256=None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.inputs
    job = json.loads(Path("job.json").read_bytes())
    native = json.loads((root / "native.json").read_bytes())
    checkpoint = (root / "checkpoint.bin").read_bytes()
    inputs = {name:(root / name).read_bytes() for name in ("original-native.json", "original-review.json", "clock.gz")}
    require(job["case"] == native["case"] and str(UUID(job["native"])) == job["native"]
            and sha(checkpoint) == job["checkpoint_sha256"]
            and str(UUID(job["original"]["reviewer"])) == job["original"]["reviewer"]
            and {name:sha(body) for name, body in inputs.items()} == job["original"]["files"],
            "same captured checkpoint and original measured review inputs")
    with gzip.open(root / "native.gz", "rb") as source:
        report = match(RawLines(source), native, (root / "catalog.txt").read_bytes(), checkpoint,
                       json.loads(inputs["original-native.json"]), json.loads(inputs["original-review.json"]),
                       gzip.decompress(inputs["clock.gz"]))
    with args.output.open("x") as stream:
        json.dump(dict(schema=SCHEMA, passed=True, whole_C02=False, case=job["case"], workflow=job["native"],
                       raw_sha256=native["stdout_sha256"], reused_review=job["original"], **report),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
