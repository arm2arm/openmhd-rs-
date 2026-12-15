"""Reconstruct every step and compulsory face of a full regular-shear wave window."""
from __future__ import annotations

import argparse
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
import gzip
import io
import json
import math
from pathlib import Path

from evolution_inputs import catalog_rows, sha
from jitter_geometry import PeriodicCover
from oblique_wave import AMPLITUDE, END, GUIDE
from review_evolution import (RawLines, SnapshotMeasurement, initial_scales, measure_snapshots, positions, snapshot,
                              snapshot_header)
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, MEAN_LIMIT, maximum, number, require
from review_metric_event_step import area, event_stage_pair, measure_ledger


def face_key(row):
    a, b = (s.decode("ascii") for s in row[1:3])
    return a, b, tuple(map(int, row[3:6]))


def regular_schedule(body, cap_count, level):
    rows = [line.split() for line in body.splitlines()]
    format_tag = b"m2c-oblique-indexed-geometry-clock-v1"
    require(rows[0] == [format_tag, b"Standing", b"512", b"4", str(cap_count).encode()],
            "registered regular geometry clock identity")
    cap = END / cap_count
    require(len(rows[1]) == 6 and rows[1][0] == b"CLOCK"
            and list(map(number, rows[1][3:])) == [0., cap, cap],
            "registered clock origin, cap and duration")
    bits, ticks = map(int, rows[1][1:3])
    require(10 <= bits <= 20 and ticks == 1 << bits and 8 <= level <= 10,
            "same represented dyadic schedule")
    plan = rows[2]
    require(plan == [b"EVENT_PLAN", b"3036", b"1"] and len(rows) == 3042,
            "complete prior regular geometry plan")
    required = defaultdict(set)
    for row in rows[3:-3]:
        require(len(row) == 16 and row[0] == b"EVENT_FACE", "complete clock witness record")
        key = face_key(row)
        component, root_bits, left_lo, left_hi, right_lo, right_hi, tick, rejected = map(int, row[6:14])
        represented = Fraction(tick, ticks)
        require(component == rejected == 0 and root_bits == 60 and
                0 <= left_lo <= left_hi < represented * (1 << root_bits) < right_lo <= right_hi <= 1 << root_bits
                and list(map(number, row[14:])) == [float(Fraction(cap) * represented)] * 2
                and key not in required[tick], "independently retained positive physical clock witness")
        required[tick].add(key)
    quantum = ticks >> level
    require(sum(map(len, required.values())) == 3036 and all(t % quantum == 0 for t in required)
            and rows[-3:] == [[b"EVENT_LEVEL", str(i).encode(), str(1 << i).encode()] for i in (8, 9, 10)],
            "complete registered uniform knots and all compulsory face locations")
    return dict(cap=cap, bits=bits, ticks=ticks, quantum=quantum, required=required)


def event_interval(line, schedule, step, level):
    row = line.split()
    require(len(row) == 16 and row[0] == b"EVENT_STEP", "certified event ledger interval")
    components, clouds, count, bits, ticks, first, last = map(int, row[1:8])
    cap, cfl, old, end, dt, weight = map(number, row[10:])
    interval = schedule["quantum"]
    require((components, clouds, count, bits, ticks) == (3036, 1, 1 << level, schedule["bits"], schedule["ticks"])
            and cap == schedule["cap"] and cfl >= cap and (first, last) == ((step - 1) * interval, step * interval)
            and [old, end, dt] == [float(Fraction(cap) * Fraction(t, ticks)) for t in (first, last, interval)]
            and 0 < weight == .5 * dt, "unchanged certified clock and exact interval endpoints")
    if step == 1:
        require(row[8:10] == [b"outgoing", b"smooth"], "actual one-sided first step")
    else:
        require(all(side in (b"smooth", b"incoming", b"outgoing") for side in row[8:10]),
                "known physical tangent sides")
    return first, last, end, dt


def snapshot_bytes(stream, step, owners, physical_time):
    header = stream.line()
    faces = snapshot_header(header, step, owners, physical_time)
    rows = [stream.line() for _ in range(owners + 2 * faces + 1)]
    require(all(rows) and rows[-1] == f"END_SNAPSHOT {step}\n".encode(), "complete measured snapshot")
    return header + b"".join(rows)


@dataclass(frozen=True)
class SnapshotRequest:
    body: bytes
    origin: dict
    velocity: dict
    step: int
    time: float
    parallel: int
    baseline: list | None
    scales: list | None
    n: int
    anchor: tuple | None


def measure_snapshot_group(requests, workers):
    """Rebuild identical exact geometry once and measure each native state separately."""
    groups = []
    results = [None] * len(requests)
    for index, request in enumerate(requests):
        stream = RawLines(io.BytesIO(request.body))
        snapshot_header(stream.line(), request.step, len(request.origin), request.time)
        start, winding, elapsed = (
            (request.origin, None, Fraction(request.time)) if request.anchor is None else request.anchor
        )
        points, windings, totals = positions(stream, start, request.velocity, request.step, elapsed,
                                            starting_winding=winding)
        require(not stream.line(), "exact measured owner and winding inventory")
        baseline, scales = request.baseline, request.scales
        if baseline is None:
            baseline, scales = totals, initial_scales(totals)
        # Compare actual dyadics and the complete periodic chart. Every
        # native stream still passes its own motion and state checks.
        key = (request.n, request.origin, points, windings)
        for geometry, members in groups:
            if geometry == key:
                break
        else:
            members = []
            groups.append((key, members))
        members.append((index, request, baseline, scales))

    for (n, original, points, windings), members in groups:
        geometry = PeriodicCover(n, points, original=original, winding=windings, dual_proposal=True)
        areas = {}

        def exact_face(key, vertices):
            weight = area(vertices)
            require(key not in areas and weight > 0 and math.isfinite(weight), "positive exact reference face area")
            areas[key] = weight

        measurements = [
            SnapshotMeasurement(RawLines(io.BytesIO(request.body)), geometry, request.step, request.time,
                                request.parallel, baseline, scales, (0., 0., 0.), None)
            for _, request, baseline, scales in members
        ]
        reports = measure_snapshots(geometry, workers, measurements, observe_face=exact_face)
        for (index, _, baseline, scales), measurement, report in zip(members, measurements, reports):
            require(not measurement.stream.line() and len(areas) == report["faces"]
                    and report["gas_budget"] <= BUDGET_LIMIT and report["scaled_mean_drift"] <= MEAN_LIMIT
                    and min(report["minimum_pressure"], report["minimum_density"]) > 0,
                    "independent window endpoint gates")
            results[index] = (report, areas if len(members) == 1 else areas.copy(), baseline, scales)
    return results


def measure_snapshot(body, origin, velocity, step, physical_time, parallel, workers, baseline=None, scales=None,
                     *, n=8, anchor=None, boost=(0., 0., 0.), once_rounded=False, round_primary=False,
                     vertex_supports=None, projected_initial=False):
    if (boost == (0., 0., 0.) and not once_rounded and not round_primary
            and vertex_supports is None and not projected_initial):
        request = SnapshotRequest(body, origin, velocity, step, physical_time, parallel, baseline, scales, n, anchor)
        return measure_snapshot_group([request], workers)[0]
    # Boosted and rounded-chart B01 windows keep their reviewed single-snapshot path.
    stream = RawLines(io.BytesIO(body))
    snapshot_header(stream.line(), step, len(origin), physical_time)
    start, winding, elapsed = (origin, None, Fraction(physical_time)) if anchor is None else anchor
    points, windings, totals = positions(stream, start, velocity, step, elapsed,
                                        starting_winding=winding, once_rounded=once_rounded,
                                        round_primary=round_primary)
    require(not stream.line(), "exact measured owner and winding inventory")
    if baseline is None:
        baseline, scales = totals, initial_scales(totals)
    # Translating the original periodic bins preserves their covering proof.
    # This common frame shift keeps the exact radius tight at later times.
    translation = tuple(Fraction(value) * Fraction(physical_time) for value in boost)
    geometry = PeriodicCover(n, points, original=origin, winding=windings, translation=translation,
                             dual_proposal=vertex_supports is None, previous_supports=vertex_supports)
    next_supports = None if vertex_supports is None else {}
    stream = RawLines(io.BytesIO(body))
    areas = {}

    def exact_face(key, vertices):
        weight = area(vertices)
        require(key not in areas and weight > 0 and math.isfinite(weight), "positive exact reference face area")
        areas[key] = weight

    report = snapshot(stream, geometry, workers, step, physical_time, parallel, baseline, scales,
                      observe_face=exact_face, boost=boost, next_supports=next_supports,
                      projected_initial=projected_initial)
    require(not stream.line() and len(areas) == report["faces"] and report["gas_budget"] <= BUDGET_LIMIT
            and report["scaled_mean_drift"] <= MEAN_LIMIT
            and min(report["minimum_pressure"], report["minimum_density"]) > 0, "independent window endpoint gates")
    if vertex_supports is not None:
        require(next_supports.keys() == origin.keys(), "complete certified support inventory")
        vertex_supports.clear()
        vertex_supports.update(next_supports)
    return report, areas, baseline, scales


def verify_ledger(rows, before, after, areas, dt, scales, stages, accepted, required_faces):
    physical = measure_ledger(rows, before, after, areas, dt, scales)
    require(all(wanted <= present.keys() for wanted, present in zip(required_faces, areas))
            and all(s["faces"] == physical["union"] for s in stages.values())
            and abs(physical["predictor_min_density"] - stages["predictor"]["min_density"]) <= LOCAL_LIMIT
            and math.dist(physical["target_mean"], GUIDE) <= MEAN_LIMIT * math.hypot(1., AMPLITUDE),
            "all required positive faces, predictor density and conservative mean are verified")
    corrector = stages["corrector"]
    require(maximum(accepted["volume_mean_B"], corrector["mean"]) <= LOCAL_LIMIT
            and abs(accepted["minimum_density"] - corrector["min_density"]) <= LOCAL_LIMIT
            and abs(accepted["minimum_pressure"] - corrector["min_pressure"]) <= LOCAL_LIMIT,
            "accepted Heun stage agrees with its independent snapshot")
    return physical


def measure(stream, native, catalog, clock, workers):
    case = native["case"]
    wave, cap_count, level = case["wave"], case["cap_count"], case["event_level"]
    require(wave in ("standing", "travelling") and case["n"] == 8 and case["threads"] == 4
            and case["mesh"] == "regular" and case["motion"] == "deforming"
            and cap_count == 128 and level in (8, 9, 10) and 1 <= workers <= 4
            and case["args"] == ["metric-event-window", wave, "catalog.txt", "4", "128", str(level)]
            and native["returncode"] == 0 and native["timed_out"] is False
            and sha(catalog) == case["catalog_sha256"], "completed same regular-shear native window")
    input_tag = b"m2c-oblique-metric-event-window-v1"
    require(stream.line().split() == [input_tag, wave.capitalize().encode(), b"512", b"4", b"128", str(level).encode()],
            "exact native window output header")
    schedule = regular_schedule(clock, cap_count, level)
    origin, velocity = {}, {}
    for row, point, speed in catalog_rows(catalog, 8):
        owner = row.split()[1].decode("ascii")
        origin[owner] = tuple(map(Fraction, point))
        velocity[owner] = tuple(Fraction(float(x)) for x in speed.split())
    owners = len(origin)
    parallel = int(wave == "standing")
    before = snapshot_bytes(stream, 0, owners, 0.)
    initial, old_areas, baseline, scales = measure_snapshot(before, origin, velocity, 0, 0., parallel, workers)
    seen = set()
    ledgers = []
    steps = 1 << level
    for step in range(1, steps + 1):
        first, last, end, dt = event_interval(stream.line(), schedule, step, level)
        stages = event_stage_pair([stream.line().split(), stream.line().split()])
        count = stages["corrector"]["faces"]
        rows = [stream.line().split() for _ in range(count)]
        after = snapshot_bytes(stream, step, owners, end)
        current, new_areas, _, _ = measure_snapshot(after, origin, velocity, step, end, parallel, workers, baseline, scales)
        required = tuple(schedule["required"].get(t, set()) for t in (first, last))
        physical = verify_ledger(rows, before, after, (old_areas, new_areas), dt, scales, stages, current, required)
        for tick, faces in zip((first, last), required):
            seen.update((tick, key) for key in faces)
        ledgers.append(dict(first=first,last=last,stages=stages,ledger=physical))
        before, old_areas = after, new_areas
    footer = stream.line().split()
    require(len(footer) == 4 and footer[:3] == [b"EVENT_WINDOW_END", str(steps).encode(), str(schedule["ticks"]).encode()]
            and number(footer[3]) == current["time"] == schedule["cap"]
            and seen == {(tick, key) for tick, faces in schedule["required"].items() for key in faces},
            "complete terminal tick and all compulsory physical face samples")
    stream.finish(native)
    return dict(intervals=steps, compulsory_face_samples=len(seen), initial=initial, final=current, ledgers=ledgers,
        max_face_exchange_error=max(p["ledger"]["exchange_error"] for p in ledgers),
        max_relative_volume_error=max(max(p["ledger"]["relative_volume_error"]) for p in ledgers),
        max_normalized_cell_gas_error=max(p["ledger"]["normalized_cell_gas_error"] for p in ledgers))


def clock_control(clock):
    required = regular_schedule(clock, 128, 8)["required"]
    require(len(required) == 1 and len(next(iter(required.values()))) == 3036, "registered all-face witness count")
    rows = clock.splitlines(keepends=True)
    bad = b"".join(rows[:3] + rows[4:])
    try:
        regular_schedule(bad, 128, 8)
    except ValueError as error:
        require(str(error) == "complete prior regular geometry plan", "missing witness was rejected by the plan inventory")
    else:
        raise ValueError("the clock accepted a missing face witness")
    return dict(passed=True, compulsory_face_samples=3036, intervals=256)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    root = args.inputs
    clock = gzip.decompress((root / "clock.gz").read_bytes())
    if args.control:
        result = clock_control(clock)
    else:
        native = json.loads((root / "native.json").read_bytes())
        job = json.loads(Path("job.json").read_bytes())
        require(job["case"] == native["case"] and job["workers"] == 4, "same selected native receipt and review layout")
        with gzip.open(root / "native.gz", "rb") as stream:
            facts = measure(RawLines(stream), native, (root / "catalog.txt").read_bytes(), clock, job["workers"])
        result = dict(schema="m2c-oblique-metric-event-window-review-v1", passed=True, whole_C02=False,
                      case=native["case"], workflow=job["native"], raw_sha256=native["stdout_sha256"], **facts)
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
