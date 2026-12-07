"""Review a checkpointed C02 wave on its exact clock and independently rebuilt evolving cells."""

import argparse
from collections import defaultdict
from contextlib import ExitStack
from dataclasses import dataclass
from fractions import Fraction
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import struct
from uuid import UUID

from checkpoint_pair_data import PairWriter
from evolution_inputs import (RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_LIMITERS_CHECKPOINT_MODE,
                              RESOLVED_LIMITERS_RESUME_MODE, RESOLVED_RESUME_PARENTS, ROUNDED_CHART,
                              ROUNDED_CHART_FIRST_WINDOW, ROUNDED_CHART_MIGRATION, SHAPES, SIZES, SPLIT_CHECKPOINT_PROFILES,
                              boost_velocity, catalog_rows, sha, split_checkpoint_translation, velocity_words)
from oblique_wave import AMPLITUDE, END, GAMMA, GUIDE
from review_evolution import RawLines, initial_scales
from review_initial import BUDGET_LIMIT, LOCAL_LIMIT, maximum, number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import (SnapshotRequest, face_key, measure_snapshot, measure_snapshot_group, snapshot_bytes,
                                        verify_ledger)


SCHEMA = "m2c-oblique-metric-checkpoint-review-v1"
PROFILE = b"m2c-oblique-metric-event-checkpoint-v1"
CHECKPOINT_DOMAIN = b"m2c-oblique-metric-window-v1"
FORMAT = 0x4D32433300000003
SPLIT_FORMAT = 0x4D3243330000000C
SPLIT_CHECKPOINT_DOMAIN = b"m2c-oblique-metric-split-boost-window-v1"
RESOLVED_FACE_FORMAT = 0x4D3243330000000D
RESOLVED_FACE_CHECKPOINT_DOMAIN = b"m2c-oblique-metric-split-resolved-face-window-v1"
RESOLVED_LIMITERS_FORMAT = 0x4D3243330000000E
RESOLVED_LIMITERS_CHECKPOINT_DOMAIN = b"m2c-oblique-metric-split-resolved-limiters-window-v1"
RESOLVED_FORMATS = {
    RESOLVED_FACE_CHECKPOINT_MODE: (RESOLVED_FACE_FORMAT, RESOLVED_FACE_CHECKPOINT_DOMAIN),
    RESOLVED_LIMITERS_CHECKPOINT_MODE: (RESOLVED_LIMITERS_FORMAT, RESOLVED_LIMITERS_CHECKPOINT_DOMAIN),
}
LEVELS = (8, 9, 10)


def read_checkpoint(body, case, *, include_gauge=False):
    def take(stream, count):
        block = stream.read(count)
        require(len(block) == count, "short checkpoint field")
        return block

    def integer(stream):
        return struct.unpack("<Q", take(stream, 8))[0]

    def sized(stream, expected):
        require(integer(stream) == expected, "checkpoint field size")
        return take(stream, expected)

    def reals(stream, count):
        values = struct.unpack(f"<{count}d", take(stream, 8 * count))
        require(all(map(math.isfinite, values)), "nonfinite checkpoint value")
        return values

    split = split_checkpoint_translation(case)
    if split is None:
        format_word, domain = FORMAT, CHECKPOINT_DOMAIN
    else:
        mode = case["args"][0]
        format_word, domain = RESOLVED_FORMATS.get(
            RESOLVED_RESUME_PARENTS.get(mode, mode), (SPLIT_FORMAT, SPLIT_CHECKPOINT_DOMAIN)
        )
    boost = boost_velocity(case) if split is None else split
    require(len(body) >= 64 and body[:16] == b"OPENMHD-RESTART\0"
            and struct.unpack("<QQ", body[16:32]) == (format_word, len(body) - 64)
            and hashlib.sha256(body[:-32]).digest() == body[-32:],
            "sealed metric checkpoint")
    stream = io.BytesIO(body[32:-32])
    if split is None:
        require(integer(stream) == 0, "registered linear-upwind induction")
    else:
        require(struct.pack("<3d", *reals(stream, 3)) == struct.pack("<3d", *split),
                "checkpoint split translation")
    sized(stream, 32)  # Source fingerprint. The native reader checks its build identity.
    require(sized(stream, 32).hex() == case["binary"], "checkpoint executable identity")
    meta = io.BytesIO(sized(stream, (8 + len(domain)) + (8 + 32) + 24))
    case_digest = hashlib.sha256(
        domain + bytes([case["wave"] == "standing"])
        + struct.pack("<I", case["cap_count"]) + bytes.fromhex(case["catalog_sha256"])
    ).digest()
    if "boost" in case:
        case_digest = hashlib.sha256(case_digest + struct.pack("<3d", *boost)).digest()
    require(sized(meta, len(domain)) == domain
            and sized(meta, 32) == case_digest, "checkpoint wave, catalog and cap")
    window, level = integer(meta), integer(meta)
    time = reals(meta, 1)[0]
    require(window > 0 and level in LEVELS and 0 < time <= END, "checkpoint window endpoint")
    require(reals(stream, 6) == (0., 0., 0., 1., 1., 1.), "checkpoint periodic unit box")
    gamma, *model = reals(stream, 8)
    parallel = int(case["wave"] == "standing")
    expected = (*GUIDE, *(parallel * value + b for value, b in zip(GUIDE, boost)), math.hypot(1., AMPLITUDE))
    require(gamma == GAMMA and maximum(model, expected) <= LOCAL_LIMIT
            and reals(stream, 1) == (time,), "checkpoint wave model and time")
    require(all(0 <= v < 1 for v in reals(stream, 3)), "checkpoint auxiliary origin")
    take(stream, 24)  # The three signed auxiliary windings occupy all i64 bit patterns.
    offset = reals(stream, 3)
    totals = reals(stream, 5)
    require(min(totals[0], totals[4]) > 0, "checkpoint initial budgets")
    count = case["n"] ** 3
    require(integer(stream) == count
            and len(body) - 32 - (32 + stream.tell()) == count * 160 + 40,
            "complete checkpoint owner inventory")
    owners = {}
    previous = ""
    for _ in range(count):
        namespace, counter = struct.unpack("<2Q", take(stream, 16))
        owner = f"{namespace:016x}{counter:016x}"
        point = reals(stream, 3)
        winding = struct.unpack("<3q", take(stream, 24))
        velocity = reals(stream, 3)
        state = reals(stream, 9)
        require(owner > previous and all(0 <= v < 1 for v in point) and min(state[0], state[4]) > 0,
                "ordered wrapped checkpoint cell and positive gas integrals")
        owners[owner] = (point, winding, velocity, state)
        previous = owner
    sized(stream, 32)  # The native reader checks the rebuilt geometry/rates witness.
    require(not stream.read(1), "checkpoint trailing bytes")
    state = dict(sha256=sha(body), bytes=len(body), window=window, level=level,
                 time=time, initial_gas=totals, owners=owners)
    if include_gauge:
        state["gauge"] = dict(guide=tuple(model[:3]), velocity=tuple(model[3:6]), offset=offset)
    return state


def checkpoint_snapshot(body, state):
    """Match all persisted cell quantities and bind the complete exported snapshot."""
    start = body.index(b"\n") + 1
    end = body.rindex(b"\nEND_SNAPSHOT ") + 1
    payload = body[start:end]
    rows = (line.split() for line in payload.splitlines() if line.startswith(b"CELL "))
    for owner, (point, winding, _, conserved) in state["owners"].items():
        row = next(rows, [])
        words = [struct.pack(">d", value).hex().encode() for value in (*point, *conserved)]
        require(len(row) == 40 and row[1] == owner.encode() and tuple(map(int, row[2:5])) == winding
                and row[5:8] + row[12:21] == words, "checkpoint and native snapshot disagree for " + owner)
    require(next(rows, None) is None, "more cells than in the checkpoint")
    return sha(payload)


def clock_bits(start, duration):
    if not math.isfinite(duration) or duration <= 0 or not math.isfinite(start + duration):
        return None
    threshold = Fraction(max(1., abs(start), duration)) / (1 << 45)
    for bits in range(20, 9, -1):
        quantum = Fraction(duration) / (1 << bits)
        if quantum >= threshold:
            return bits if float(Fraction(start) + quantum) > start else None
    return None


def read_schedule(stream, case, owners, start, parent_sha, *, begins_window=True):
    if begins_window:
        begin = stream.line().split()
        require(begin == [b"EVENT_WINDOW_BEGIN", str(case["window"]).encode(), (parent_sha or "-").encode()],
                "native original checkpoint link")
    certificate = hashlib.sha256()

    def plan_row():
        raw = stream.line()
        certificate.update(raw)
        return raw.split()

    row = plan_row()
    require(len(row) == 7 and row[0] == b"CLOCK", "complete native absolute clock")
    bits, ticks = map(int, row[1:3])
    anchor, cfl, cap, duration = map(number, row[3:])
    require(anchor == start and cap == END / case["cap_count"] and cfl > 0 and 0 <= start < END,
            "window anchor, CFL and registered cap")
    remaining = END - start
    nominal = min(cap, cfl, remaining)
    stop = start + nominal
    half = .5 * remaining
    split = nominal > half and (stop > END or (stop < END and clock_bits(stop, END - stop) is None))
    require(duration == (half if split else nominal)
            and bits == clock_bits(start, duration) and ticks == 1 << bits and start < start + duration <= END,
            "representable capped clock and endpoint")
    row = plan_row()
    require(len(row) == 3 and row[0] == b"EVENT_PLAN", "native event plan header")
    components, clouds = map(int, row[1:])
    require(components >= 0 and 0 <= clouds <= 64 and (components != 0) <= clouds,
            "nonnegative component count and bounded rounded cloud inventory")
    required = defaultdict(set)
    keys = set()
    for _ in range(components):
        row = plan_row()
        require(len(row) == 16 and row[0] == b"EVENT_FACE", "complete face witness")
        key = face_key(row)
        lo, hi, image = key
        component, root_bits, left_lo, left_hi, right_lo, right_hi, tick, rejected = map(int, row[6:14])
        elapsed = Fraction(duration) * Fraction(tick, ticks)
        physical = Fraction(start) + elapsed
        require(lo in owners and hi in owners and lo <= hi and (lo != hi or any(image))
                and component >= 0 and (key, component) not in keys and key not in required[tick]
                and root_bits == 60 and 0 < tick < ticks and rejected >= 0
                and 0 <= left_lo <= left_hi < Fraction(tick, ticks) * (1 << root_bits)
                < right_lo <= right_hi <= 1 << root_bits
                and list(map(number, row[14:])) == [float(elapsed), float(physical)],
                "unique represented time strictly within each face component")
        keys.add((key, component))
        required[tick].add(key)
    require(len(required) <= clouds, "all witness times have a materialized cloud")
    counts = {}
    previous = 0
    for level in LEVELS:
        row = plan_row()
        require(len(row) == 3 and row[:2] == [b"EVENT_LEVEL", str(level).encode()], "ordered refinement ledger")
        intervals = int(row[2])
        require(max(1 << level, len(required) + 1, previous) <= intervals <= ticks,
                "refinement covers its uniform anchors and compulsory witnesses")
        counts[level] = previous = intervals
    return dict(start=start, end=start + duration, bits=bits, ticks=ticks, cap=cap, cfl=cfl,
                duration=duration, counts=counts, required=required, clouds=clouds,
                components=components, plan_sha256=certificate.hexdigest())


def schedule_identity(schedule):
    return dict(start=schedule["start"], end=schedule["end"], duration=schedule["duration"],
                bits=schedule["bits"], ticks=schedule["ticks"], plan_sha256=schedule["plan_sha256"],
                counts={str(level): intervals for level, intervals in schedule["counts"].items()})


def read_interval(row, schedule, level, first):
    require(len(row) == 16 and row[0] == b"EVENT_STEP", "ordered native physical step")
    count, clouds, intervals, bits, ticks, old, last = map(int, row[1:8])
    cap, cfl, before, after, dt, weight = map(number, row[10:])
    start, duration = Fraction(schedule["start"]), Fraction(schedule["duration"])
    left, right, length = (duration * Fraction(tick, schedule["ticks"]) for tick in (first, last, last - first))
    require((count, clouds, intervals, bits, ticks) ==
            (schedule["components"], schedule["clouds"], schedule["counts"][level], schedule["bits"], schedule["ticks"])
            and cap == schedule["cap"] and cfl == schedule["cfl"] and old == first < last <= ticks
            and before == float(start + left) < after == float(start + right)
            and 0 < dt == float(length) and weight == .5 * dt
            and all(side in (b"smooth", b"incoming", b"outgoing") for side in row[8:10]),
            "same represented branch and positive, contiguous Heun time")
    return last, after, dt, right


def previous_state(checkpoint, review, case):
    old = review["case"]
    parent_level = 10
    mode = (case.get("args") or [""])[0]
    if mode in RESOLVED_RESUME_PARENTS:
        parent_level = 8
        parent_mode = RESOLVED_RESUME_PARENTS[mode] if case["window"] == 2 else mode
        require((old.get("args") or [""])[0] == parent_mode and old.get("boost") == case["boost"]
                and old.get("source") == case["source"], "same resolved-face parent profile, source and boost")
    require(review["schema"] == SCHEMA and review["passed"] is True
            and (old["window"], old["event_level"]) == (case["window"] - 1, parent_level)
            and old.get("periodic_chart") == case.get("periodic_chart")
            and all(old[key] == case[key] for key in ("binary", "wave", "n", "mesh", "motion",
                                                     "cap_count", "catalog_sha256", "threads"))
            and review["checkpoint"]["sha256"] == checkpoint["sha256"]
            and review["checkpoint"]["time"] == checkpoint["time"] == review["final"]["time"] < END
            and checkpoint["window"] == old["window"] and checkpoint["level"] == parent_level,
            "same previously reviewed checkpoint at the required parent level")
    baseline = review["initial_gas"]
    require(len(baseline) == 5 and all(map(math.isfinite, baseline)) and min(baseline[0], baseline[4]) > 0,
            "original independently measured conservation baseline")
    return baseline


def checkpoint_parent(parent, prior, case, original=None):
    """Verify the original state and any change to its checkpoint envelope."""
    saved = read_checkpoint(parent, case)
    require(saved["sha256"] == case["parent_sha256"] and prior is not None, "pinned parent state")
    if original is None:
        return saved, previous_state(saved, prior, case), None

    old = prior["case"]
    require(case["window"] == ROUNDED_CHART_FIRST_WINDOW
            and case["args"][0] == RESOLVED_LIMITERS_RESUME_MODE
            and case.get("periodic_chart") == ROUNDED_CHART and old.get("periodic_chart") is None
            and old["source"] != case["source"] and old["binary"] != case["binary"],
            "registered exact-to-rounded B01 checkpoint transition")
    legacy = dict(case, source=old["source"], binary=old["binary"], periodic_chart=None)
    previous = read_checkpoint(original, old)
    baseline = previous_state(previous, prior, legacy)

    # The translated envelope starts with three binary64 coordinates and two sized digests.
    source_start = 32 + 3 * 8 + 8
    source_end = source_start + 32
    executable_start = source_end + 8
    executable_end = executable_start + 32
    require(len(original) == len(parent)
            and original[:source_start] == parent[:source_start]
            and original[source_start:source_end] != parent[source_start:source_end]
            and original[source_end:executable_start] == parent[source_end:executable_start]
            and original[executable_end:-32] == parent[executable_end:-32],
            "migration preserves every checkpoint byte outside its build fingerprints and seal")
    migration = dict(schema=ROUNDED_CHART_MIGRATION, original_checkpoint_sha256=previous["sha256"],
                     checkpoint_sha256=saved["sha256"], original_source=old["source"], original_binary=old["binary"],
                     source=case["source"], binary=case["binary"])
    return saved, baseline, migration


def checkpoint_snapshots(stream, native, catalog, checkpoint, parent=None, prior=None, *, pair_writer=None,
                         capture_boost_endpoints=False, reuse_vertex_supports=False, original_parent=None):
    """Yield each endpoint snapshot request and return the independent window report."""
    case = native["case"]
    wave, n, level = case["wave"], case["n"], case["event_level"]
    first = parent is None
    mode = "metric-event-checkpoint" if first else "metric-event-resume"
    split = split_checkpoint_translation(case)
    chart = case.get("periodic_chart")
    require(chart is None or (chart == ROUNDED_CHART and split is not None),
            "registered primary chart for the split periodic solver")
    boost = boost_velocity(case) if split is None else split
    if split is not None:
        mode = case["args"][0]
        require(first == (mode not in RESOLVED_RESUME_PARENTS), "same split B01 checkpoint lineage")
    elif "boost" in case:
        require(first, "original B01 profile requires a fresh boosted initial state")
        mode = "metric-event-boost-checkpoint"
    threads = str(8 if n == 64 else 4).encode()
    arguments = [mode, wave, "catalog.txt", threads.decode(), str(case["cap_count"]), str(level)]
    if "boost" in case:
        arguments.append(str(case["boost"]))
    arguments.extend(["checkpoint.bin"] if first else ["parent.bin", "checkpoint.bin"])
    require(wave in ("standing", "travelling") and n in SIZES and str(case["threads"]).encode() == threads
            and case["mesh"] in SHAPES and case["motion"] == "deforming"
            and case["cap_count"] in (16 * n, 32 * n) and level in LEVELS
            and type(case["window"]) is int and (case["window"] == 1 if first else case["window"] > 1)
            and case["args"] == arguments
            and native["returncode"] == 0 and native["timed_out"] is False
            and sha(catalog) == case["catalog_sha256"], "completed selected checkpointed C02 branch")
    profile = PROFILE if split is None else SPLIT_CHECKPOINT_PROFILES[mode].encode()
    tag = [profile, wave.capitalize().encode(), str(n**3).encode(), threads,
           str(case["cap_count"]).encode(), str(level).encode()]
    require(stream.line().split() == tag, "native checkpointed C02 trace")
    if split is not None:
        shift = [struct.pack(">d", value).hex().encode() for value in split]
        require(stream.line().split() == [b"SPLIT_TRANSLATION", *shift], "native split translation words")
    origin, velocity, checkpoint_velocity = {}, {}, {}
    for row, point, speed in catalog_rows(catalog, n):
        require(speed == velocity_words("deforming", point), "registered generator velocity words")
        owner = row.split()[1].decode("ascii")
        origin[owner] = tuple(map(Fraction, point))
        values = tuple(map(float, speed.split()))
        if split is None:
            velocity[owner] = tuple(Fraction(value + b) for value, b in zip(values, boost))
            checkpoint_velocity[owner] = velocity[owner]
        else:
            # The restart stores deformation speeds. The trajectory combines their exact words.
            checkpoint_velocity[owner] = tuple(map(Fraction, values))
            velocity[owner] = tuple(value + Fraction(b) for value, b in zip(checkpoint_velocity[owner], boost))
    ending = read_checkpoint(checkpoint, case)
    require((ending["window"], ending["level"]) == (case["window"], level), "new checkpoint ordinal and level")
    states = [ending]
    migration = None
    if first:
        require(original_parent is None, "a checkpoint transition requires an original parent")
        start, parent_sha, baseline = 0., None, None
        points, winding = origin, dict.fromkeys(origin, (0, 0, 0))
    else:
        saved, baseline, migration = checkpoint_parent(parent, prior, case, original_parent)
        start, parent_sha = saved["time"], saved["sha256"]
        points = {k: tuple(map(Fraction, value[0])) for k, value in saved["owners"].items()}
        winding = {k: value[1] for k, value in saved["owners"].items()}
        states.append(saved)
    for state in states:
        require(state["owners"].keys() == origin.keys()
                and all(tuple(map(Fraction, value[2])) == checkpoint_velocity[key]
                        for key, value in state["owners"].items()),
                "checkpoint generator identities and prescribed motion")
    before = snapshot_bytes(stream, 0, len(origin), start)
    initial_snapshot = before if capture_boost_endpoints else None
    if pair_writer is not None:
        pair_writer.start(before)
    resumed_snapshot_sha256 = None
    if not first:
        resumed_snapshot_sha256 = checkpoint_snapshot(before, saved)
        require(resumed_snapshot_sha256 == prior["snapshot_sha256"],
                "bit-identical parent and resumed snapshot")
    else:
        require(case.get("parent_sha256") is None, "first checkpoint has no predecessor")
    schedule = read_schedule(stream, case, origin, start, parent_sha)
    if split is not None and first:
        require(schedule["components"] == 3036 and schedule["duration"] == schedule["cap"],
                "registered first split B01 window and continuous components")
    scales = None if baseline is None else initial_scales(baseline)
    parallel = int(wave == "standing")
    vertex_supports = {} if reuse_vertex_supports else None
    options = dict(boost=boost, once_rounded=split is not None, round_primary=chart is not None,
                   vertex_supports=vertex_supports)
    initial, areas, baseline, scales = yield snapshot_call(SnapshotRequest(
        before, origin, velocity, 0, start, parallel, baseline, scales, n, (points, winding, Fraction(0)),
    ), options)
    for state in states:
        require(all(abs(a - b) <= BUDGET_LIMIT * scale for a, b, scale in zip(state["initial_gas"], baseline, scales)),
                "checkpoint retains the original conservation scales")
    steps = schedule["counts"][level]
    seen, visited, ledgers = set(), {0}, []
    tick = 0
    for index in range(1, steps + 1):
        last, time, dt, elapsed = read_interval(stream.line().split(), schedule, level, tick)
        stages = event_stage_pair([stream.line().split(), stream.line().split()])
        rows = [stream.line().split() for _ in range(stages["corrector"]["faces"])]
        after = snapshot_bytes(stream, index, len(origin), time)
        elapsed_arg = elapsed if split is None else Fraction(float(elapsed))
        current, new_areas, _, _ = yield snapshot_call(SnapshotRequest(
            after, origin, velocity, index, time, parallel, baseline, scales, n, (points, winding, elapsed_arg),
        ), options)
        required = tuple(schedule["required"].get(t, set()) for t in (tick, last))
        physical = verify_ledger(rows, before, after, (areas, new_areas), dt, scales, stages, current, required)
        if pair_writer is not None:
            pair_writer.interval(tick, last, dt, rows)
        for t, faces in zip((tick, last), required):
            seen.update((t, key) for key in faces)
        ledgers.append(dict(first=tick, last=last, stages=stages, ledger=physical))
        visited.add(last)
        tick, before, areas = last, after, new_areas
    footer = stream.line().split()
    require(len(footer) == 4 and footer[:3] == [b"EVENT_WINDOW_END", str(steps).encode(), str(tick).encode()]
            and tick == schedule["ticks"] and number(footer[3]) == current["time"] == schedule["end"] == ending["time"],
            "completed all intervals at the announced checkpoint time")
    require(set(range(0, tick + 1, tick >> level)) <= visited
            and seen == {(t, key) for t, keys in schedule["required"].items() for key in keys},
            "all uniform anchors and independently measured compulsory face samples")
    require(stream.line().split() == [b"EVENT_CHECKPOINT", str(case["window"]).encode(),
            str(ending["bytes"]).encode(), ending["sha256"].encode()], "same emitted checkpoint receipt")
    stream.finish(native)
    seen_hash = checkpoint_snapshot(before, ending)
    if pair_writer is not None:
        pair_writer.finish(before)
    report = dict(initial=initial, final=current, initial_gas=baseline, snapshot_sha256=seen_hash,
                clock=schedule_identity(schedule),
                checkpoint={k: v for k, v in ending.items() if k != "owners"},
                parent_sha256=parent_sha, intervals=steps, compulsory_face_samples=len(seen),
                ledgers=ledgers,
                max_face_exchange_error=max(p["ledger"]["exchange_error"] for p in ledgers),
                max_relative_volume_error=max(max(p["ledger"]["relative_volume_error"]) for p in ledgers),
                max_normalized_cell_gas_error=max(p["ledger"]["normalized_cell_gas_error"] for p in ledgers))
    if migration is not None:
        report["parent_migration"] = migration
    if initial_snapshot is not None:
        report["boost_endpoints"] = [
            [row.decode("ascii") for row in body.splitlines() if row.startswith(b"CELL ")]
            for body in (initial_snapshot, before)
        ]
    if mode in RESOLVED_RESUME_PARENTS:
        report["initial_snapshot_sha256"] = resumed_snapshot_sha256
    return report


@dataclass(frozen=True)
class OptionedSnapshot:
    """A boosted, split or rounded-chart B01 snapshot measured on its reviewed path."""
    request: SnapshotRequest
    options: dict

    @property
    def time(self):
        return self.request.time


def snapshot_call(request, options):
    plain = (tuple(options["boost"]) == (0., 0., 0.) and not options["once_rounded"]
             and not options["round_primary"] and options["vertex_supports"] is None)
    return request if plain else OptionedSnapshot(request, options)


def drive_checkpoint_streams(streams, workers):
    pending = {index: next(stream) for index, stream in enumerate(streams)}
    reports = [None] * len(streams)
    while pending:
        time = min(request.time for request in pending.values())
        ready = [index for index, request in pending.items() if request.time == time]
        plain = [index for index in ready if not isinstance(pending[index], OptionedSnapshot)]
        results = dict(zip(plain, measure_snapshot_group([pending[index] for index in plain], workers)))
        for index in ready:
            if index not in results:
                call = pending[index]
                r = call.request
                results[index] = measure_snapshot(r.body, r.origin, r.velocity, r.step, r.time, r.parallel, workers,
                                                  r.baseline, r.scales, n=r.n, anchor=r.anchor, **call.options)
        for index in ready:
            try:
                pending[index] = streams[index].send(results[index])
            except StopIteration as finished:
                reports[index] = finished.value
                del pending[index]
    return reports


def measure_checkpoint_group(streams, workers):
    """Measure checkpoint streams in time order while keeping each ledger independent."""
    require(type(workers) is int and 1 <= workers <= 8, "registered checkpoint review workers")
    return drive_checkpoint_streams(streams, workers)


def measure(stream, native, catalog, checkpoint, workers, parent=None, prior=None, *,
            pair_writer=None, capture_boost_endpoints=False, reuse_vertex_supports=False, original_parent=None):
    require(type(workers) is int and 1 <= workers <= 12, "registered checkpoint review workers")
    requests = checkpoint_snapshots(stream, native, catalog, checkpoint, parent, prior, pair_writer=pair_writer,
                                    capture_boost_endpoints=capture_boost_endpoints,
                                    reuse_vertex_supports=reuse_vertex_supports, original_parent=original_parent)
    return drive_checkpoint_streams([requests], workers)[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pair-records", type=Path)
    parser.add_argument("--boost-endpoints", action="store_true")
    args = parser.parse_args()
    root = args.inputs
    native = json.loads((root / "native.json").read_bytes())
    job = json.loads(Path("job.json").read_bytes())
    require(job["case"] == native["case"] and str(UUID(job["native"])) == job["native"],
            "same selected native receipt")
    parent = prior = None
    if job["parent"] is not None:
        parent = (root / "parent.bin").read_bytes()
        raw = (root / "parent-review.json").read_bytes()
        require(job["parent"] == dict(checkpoint=sha(parent), review=sha(raw)), "prior reviewed input pins")
        prior = json.loads(raw)
    checkpoint = (root / "checkpoint.bin").read_bytes()
    require(sha(checkpoint) == job["checkpoint_sha256"], "new checkpoint input pin")
    with ExitStack() as stack:
        source = stack.enter_context(gzip.open(root / "native.gz", "rb"))
        writer = None
        if args.pair_records is not None:
            output = stack.enter_context(args.pair_records.open("xb"))
            writer = PairWriter(stack.enter_context(gzip.GzipFile(filename="", fileobj=output, mode="wb", mtime=0)))
        report = measure(RawLines(source), native, (root / "catalog.txt").read_bytes(),
                         checkpoint, job["workers"], parent, prior, pair_writer=writer,
                         capture_boost_endpoints=args.boost_endpoints)
    if writer is not None:
        report["pair_records"] = writer.identity(args.pair_records, native)
    if native["case"]["args"][0] in RESOLVED_RESUME_PARENTS:
        report["parent_review_sha256"] = job["parent"]["review"]
    with args.output.open("x") as stream:
        json.dump(dict(schema=SCHEMA, passed=True, whole_C02=False, case=native["case"],
                       workflow=job["native"], raw_sha256=native["stdout_sha256"], **report),
                  stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")


if __name__ == "__main__":
    main()
