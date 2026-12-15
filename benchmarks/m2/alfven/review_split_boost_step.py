"""Reconstruct the first Heun step of a jointly boosted split trajectory."""

import argparse
from fractions import Fraction
import json
import math
from pathlib import Path

from evolution_inputs import BOOSTS, ROUNDED_CHART, catalog_rows, sha, velocity_words
from oblique_wave import AMPLITUDE
from review_boost import checkpoint_workflow_id, compare_snapshot
from review_checkpoint_window import read_interval, read_schedule, schedule_identity
from review_evolution import RawLines
from review_initial import MEAN_LIMIT, number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import measure_snapshot, snapshot_bytes, verify_ledger


SCHEMA = "m2c-oblique-metric-split-boost-first-step-review-v1"
PROJECTED = "metric-event-split-projected-step"
COMPACT = "metric-event-split-projected-compact-step"
PROFILES = {
    COMPACT: b"m2c-oblique-metric-split-projected-compact-step-v1",
    PROJECTED: b"m2c-oblique-metric-split-projected-step-v1",
    "metric-event-split-boost-step": b"m2c-oblique-metric-split-boost-step-v1",
    "metric-event-split-resolved-face-step": b"m2c-oblique-metric-split-resolved-face-step-v1",
    "metric-event-split-resolved-limiters-step": b"m2c-oblique-metric-split-resolved-limiters-step-v1",
}


def translation(case):
    index = case["boost"]
    require(type(index) is int and index in (0, 1, 2), "registered split translation")
    return (0., 0., 0.) if index == 0 else BOOSTS[index]


def measure(stream, native, catalog, workers):
    case = native["case"]
    wave, boost = case["wave"], translation(case)
    mode = case["args"][0]
    chart = case.get("periodic_chart")
    require(chart in (None, ROUNDED_CHART), "known periodic chart")
    require((case["n"], case["mesh"], case["motion"], case["cap_count"], case["event_level"], case["threads"])
            == (8, "regular", "deforming", 128, 8, 4)
            and wave in ("standing", "travelling") and 1 <= workers <= 4 and mode in PROFILES
            and case["args"] == [mode, wave, "catalog.txt", "4", "128", "8", str(case["boost"])]
            and native["returncode"] == 0 and native["timed_out"] is False
            and sha(catalog) == case["catalog_sha256"], "completed selected split-translation step")
    require(stream.line().split() == [PROFILES[mode], wave.capitalize().encode(), b"512", b"4", b"128", b"8"],
            "exact split step header")
    shift = stream.line().split()
    require(len(shift) == 4 and shift[0] == b"SPLIT_TRANSLATION" and tuple(map(number, shift[1:])) == boost,
            "native recorded the selected split translation")
    origin, velocity = {}, {}
    for row, point, speed in catalog_rows(catalog, 8):
        require(speed == velocity_words("deforming", point), "original deformation velocity words")
        owner = row.split()[1].decode("ascii")
        origin[owner] = tuple(map(Fraction, point))
        velocity[owner] = tuple(Fraction(float(v)) + Fraction(b) for v, b in zip(speed.split(), boost))
    before = snapshot_bytes(stream, 0, len(origin), 0.)
    schedule = read_schedule(stream, case, origin, 0., None, begins_window=False)
    require(schedule["components"] == 3036 and schedule["duration"] == schedule["cap"],
            "same original continuous component count and registered nominal cap")
    last, end, dt, elapsed = read_interval(stream.line().split(), schedule, 8, 0)
    require(last == min(schedule["ticks"] >> 8, *schedule["required"]),
            "first represented knot of the registered relative-shear branch")
    stage = event_stage_pair([stream.line().split(), stream.line().split()])
    rows = [stream.line().split() for _ in range(stage["corrector"]["faces"])]
    after = snapshot_bytes(stream, 1, len(origin), end)
    stream.finish(native)
    parallel = int(wave == "standing")
    initial, old_areas, totals, scales = measure_snapshot(
        before, origin, velocity, 0, 0., parallel, workers, boost=boost, once_rounded=True,
        round_primary=chart == ROUNDED_CHART, projected_initial=mode in (PROJECTED, COMPACT),
    )
    final, new_areas, _, _ = measure_snapshot(
        after, origin, velocity, 1, end, parallel, workers, totals, scales,
        anchor=(origin, None, Fraction(float(elapsed))), boost=boost, once_rounded=True,
        round_primary=chart == ROUNDED_CHART,
    )
    required = tuple(schedule["required"].get(tick, set()) for tick in (0, last))
    ledger = verify_ledger(rows, before, after, (old_areas, new_areas), dt, scales, stage, final, required)
    endpoints = [[row.decode("ascii") for row in body.splitlines() if row.startswith(b"CELL ")]
                 for body in (before, after)]
    return dict(schema=SCHEMA, passed=True, whole_C02=False, physical_steps=1, case=case,
                raw_sha256=native["stdout_sha256"], clock=schedule_identity(schedule),
                first_tick=last, initial=initial, final=final, stages=stage, ledger=ledger,
                boost_endpoints=endpoints)


def compare_steps(base, shifted):
    old, new = base["case"], shifted["case"]
    require(old["boost"] == 0 and new["boost"] in (1, 2)
            and old["args"][:-1] == new["args"][:-1]
            and {k: v for k, v in old.items() if k not in ("args", "boost")}
                == {k: v for k, v in new.items() if k not in ("args", "boost")}
            and checkpoint_workflow_id(base["workflow"]) != checkpoint_workflow_id(shifted["workflow"])
            and base["first_tick"] == shifted["first_tick"]
            and base["final"]["time"] == shifted["final"]["time"], "same actual first split interval")
    samples = []
    for report in (base, shifted):
        require(report["schema"] == SCHEMA and report["passed"] is True and report["physical_steps"] == 1
                and len(report["boost_endpoints"]) == 2, "independently reviewed first Heun step")
        endpoints = []
        for rows in report["boost_endpoints"]:
            cells = {}
            for row in rows:
                tag, owner, x, y, z, *fields = row.encode().split()
                require(tag == b"CELL" and owner not in cells and len(fields) == 35,
                        "one exact row per endpoint cell")
                cells[owner] = ((int(x), int(y), int(z)), [number(word) for word in fields])
            require(len(cells) == 512, "complete endpoint owner inventory")
            endpoints.append(cells)
        samples.append(endpoints)
    boost = translation(new)
    comparisons = [compare_snapshot(a, b, t, boost, int(old["wave"] == "standing"))
                   for a, b, t in zip(*samples, (0., base["final"]["time"]))]
    mean = [math.dist(base[k]["volume_mean_B"], shifted[k]["volume_mean_B"]) / math.hypot(1., AMPLITUDE)
            for k in ("initial", "final")]
    return dict(schema="m2c-b01-split-first-step-pair-v1", source=old["source"], wave=old["wave"], boost=boost,
                native_workflows=[r["workflow"] for r in (base, shifted)],
                raw_sha256=[r["raw_sha256"] for r in (base, shifted)], snapshots=comparisons,
                scaled_mean_difference=mean, physical_steps=1, whole_C02=False,
                passed=max(mean) <= MEAN_LIMIT and all(r["geometry_passed"] and r["state_passed"] for r in comparisons))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    single = sub.add_parser("case")
    for name in ("native", "catalog", "raw", "output"):
        single.add_argument(name, type=Path)
    single.add_argument("--workers", type=int, default=4)
    pair = sub.add_parser("pair")
    for name in ("base", "shifted", "output"):
        pair.add_argument(name, type=Path)
    args = parser.parse_args()
    if args.command == "case":
        native = json.loads(args.native.read_bytes())
        with args.raw.open("rb") as stream:
            result = measure(RawLines(stream), native, args.catalog.read_bytes(), args.workers)
    else:
        result = compare_steps(json.loads(args.base.read_bytes()), json.loads(args.shifted.read_bytes()))
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
