"""Verify one 16-cubed coupled step against independently rebuilt cells and its geometry clock."""

import argparse
from fractions import Fraction
import gzip
import io
import json
from pathlib import Path
import struct
from uuid import UUID

from evolution_inputs import catalog_rows, sha, velocity_words
from oblique_wave import END
from review_checkpoint_window import clock_bits, read_interval, read_schedule, schedule_identity
from review_evolution import RawLines
from review_initial import number, require
from review_metric_event_step import event_stage_pair
from review_metric_event_window import measure_snapshot, snapshot_bytes, verify_ledger


N = 16
CAP = 256
LEVEL = 8
MESHES = ("regular", "jitter")
CLOCK_TAG = b"m2c-oblique-indexed-geometry-clock-v1"
STEP_TAG = b"m2c-oblique-metric-event-step-v1"
SCHEMA = "m2c-oblique-scaled-metric-step-review-v1"


def geometry_schedule(clock, receipt, owners, cfl_word):
    require(clock.line().split() == [CLOCK_TAG, b"Standing", b"4096", b"4", b"256"],
            "registered scaled geometry-clock header")
    row = clock.line().split()
    require(len(row) == 6 and row[0] == b"CLOCK"
            and list(map(number, row[3:])) == [0., END / CAP, END / CAP],
            "geometry clock has the registered origin, cap and duration")
    require(number(cfl_word) >= END / CAP, "coupled CFL shortened the measured geometry clock")
    # The geometry-only command has no gas CFL or checkpoint link. Supply
    # the measured CFL from the coupled step and a first-window reader header.
    header = b"EVENT_WINDOW_BEGIN 1 -\n" + b" ".join(row[:4] + [cfl_word] + row[4:]) + b"\n"
    records = io.BytesIO()
    records.write(header)
    while record := clock.line():
        records.write(record)
    clock.finish(receipt)
    records.seek(0)
    framed = RawLines(records)
    plan = read_schedule(framed, {"window": 1, "cap_count": CAP}, owners, 0., None)
    require(plan["components"] > 0 and not framed.line(), "complete measured scaled face plan")
    return plan


def measure(stream, clock, native, clock_receipt, catalog, workers):
    case, geometry = native["case"], clock_receipt["case"]
    require(case["n"] == N and case["wave"] == "standing" and case["mesh"] in MESHES
            and case["motion"] == "deforming" and case["threads"] == 4 and case["cap_count"] == CAP
            and case["event_level"] == LEVEL and 1 <= workers <= 4
            and case["args"] == ["metric-event-step", "standing", "catalog.txt", "4", "256", "8"]
            and geometry["args"] == ["geometry-clock", "standing", "catalog.txt", "4", "256"]
            and all(case[k] == geometry[k] for k in (
                "source", "build", "binary", "catalog_sha256", "catalog_receipt_sha256",
                "n", "wave", "mesh", "motion", "threads", "cap_count"
            ))
            and sha(catalog) == case["catalog_sha256"]
            and all(r["returncode"] == 0 and r["timed_out"] is False for r in (native, clock_receipt)),
            "same completed scaled clock and physical branch selection")
    require(stream.line().split() == [STEP_TAG, b"Standing", b"4096", b"4", b"256", b"8"],
            "registered scaled physical-step header")
    origin, velocity = {}, {}
    for row, point, speed in catalog_rows(catalog, N):
        require(speed == velocity_words("deforming", point), "registered mesh velocity words")
        owner = row.split()[1].decode("ascii")
        origin[owner] = tuple(map(Fraction, point))
        velocity[owner] = tuple(Fraction(float(v)) for v in speed.split())
    before = snapshot_bytes(stream, 0, N**3, 0.)
    step = stream.line().split()
    require(len(step) == 16 and step[0] == b"EVENT_STEP", "complete physical-step record")
    plan = geometry_schedule(clock, clock_receipt, origin, step[11])
    last, end, dt, elapsed = read_interval(step, plan, LEVEL, 0)
    require(last <= (plan["ticks"] >> LEVEL) and not any(0 < tick < last for tick in plan["required"]),
            "first physical step may not skip a uniform node or compulsory face")
    stages = event_stage_pair([stream.line().split(), stream.line().split()])
    rows = [stream.line().split() for _ in range(stages["corrector"]["faces"])]
    after = snapshot_bytes(stream, 1, N**3, end)
    stream.finish(native)

    winding = dict.fromkeys(origin, (0, 0, 0))
    initial, old_areas, baseline, scales = measure_snapshot(
        before, origin, velocity, 0, 0., 1, workers, n=N, anchor=(origin, winding, Fraction(0))
    )
    final, new_areas, _, _ = measure_snapshot(
        after, origin, velocity, 1, end, 1, workers, baseline, scales,
        n=N, anchor=(origin, winding, elapsed)
    )
    wanted = plan["required"].get(last, set())
    ledger = verify_ledger(rows, before, after, (old_areas, new_areas), dt, scales, stages, final,
                           (set(), wanted))
    return dict(clock=schedule_identity(plan), last_tick=last, dt=dt, stages=stages, ledger=ledger,
                compulsory_faces_sampled=len(wanted), initial=initial, final=final)


def control():
    # One manufactured interior witness, used solely to exercise the parser.
    cap = END / CAP
    bits = clock_bits(0., cap)
    ticks = 1 << bits
    word = struct.pack(">d", cap).hex()
    midpoint = struct.pack(">d", cap / 2).hex()
    raw = (
        f"{CLOCK_TAG.decode()} Standing 4096 4 256\n"
        f"CLOCK {bits} {ticks} {'0'*16} {word} {word}\n"
        f"EVENT_PLAN 1 1\nEVENT_FACE a b 0 0 0 0 60 0 0 {1<<60} {1<<60} {ticks//2} 0 {midpoint} {midpoint}\n"
        "EVENT_LEVEL 8 256\nEVENT_LEVEL 9 512\nEVENT_LEVEL 10 1024\n"
    ).encode()
    counted = RawLines(io.BytesIO(raw))
    while counted.line():
        pass
    receipt = dict(native_stdout_bytes=len(raw), stdout_sha256=sha(raw), counts=dict(counted.counts))

    def parse(body, cfl_word):
        return geometry_schedule(RawLines(io.BytesIO(body)), receipt, {"a", "b"}, cfl_word)

    plan = parse(raw, word.encode())
    require(plan["required"] == {ticks // 2: {("a", "b", (0, 0, 0))}}, "preserved measured face and tick")
    for changed, cfl, reason in (
        (raw, midpoint.encode(), "coupled CFL shortened"),
        (raw.replace(b"a b 0", b"a b 1", 1), word.encode(), "native stdout hash"),
    ):
        try:
            parse(changed, cfl)
        except ValueError as exc:
            require(reason in str(exc), "wrong geometry clock rejection")
        else:
            raise ValueError("the clock reader accepted changed input")
    return {"passed": True}


def review(root):
    origin = json.loads((root / "origin.json").read_bytes())
    ids = [origin[key] for key in ("native", "clock", "import_parent")]
    require(len(set(ids)) == len(ids) and all(str(UUID(uid)) == uid for uid in ids),
            "distinct native, geometry and import workflow identities")
    names = ("native.json", "native.gz", "geometry.json", "geometry.gz", "catalog.txt")
    files = {name: (root / name).read_bytes() for name in names}
    require(origin["files"] == {name: sha(body) for name, body in files.items()}, "original review inputs")
    native, geometry = (json.loads(files[name]) for name in ("native.json", "geometry.json"))
    require(all(origin[key] == native["case"][key] for key in ("source", "build", "binary")),
            "same original compiled driver")
    with (
        gzip.GzipFile(fileobj=io.BytesIO(files["native.gz"])) as steps,
        gzip.GzipFile(fileobj=io.BytesIO(files["geometry.gz"])) as clock,
    ):
        result = measure(RawLines(steps), RawLines(clock), native, geometry, files["catalog.txt"], origin["workers"])
    return dict(schema=SCHEMA, passed=True, whole_C02=False, case=native["case"], origin=origin, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    args = parser.parse_args()
    summary = control() if args.control else review(args.inputs)
    with args.output.open("x") as out:
        json.dump(summary, out, sort_keys=True, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
