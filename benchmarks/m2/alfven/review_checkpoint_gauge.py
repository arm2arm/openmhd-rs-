"""Replay the accepted constant-gauge update through a deforming B01 chain."""

import argparse
from fractions import Fraction
import math
from pathlib import Path
import struct

from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import RESOLVED_WINDOW_MODES
from oblique_wave import AMPLITUDE, GUIDE
from review_b01_period import review_frame
from review_checkpoint_window import read_checkpoint
from review_evolution import RawLines
from review_initial import number, require
from review_metric_event_step import event_stage_pair
from slurm_b01_window import read, write


def cross_rates(velocity, field):
    exact, rounded = [], []
    for j, k in ((1, 2), (2, 0), (0, 1)):
        left = Fraction(velocity[j]) * Fraction(field[k])
        right = Fraction(velocity[k]) * Fraction(field[j])
        exact.append(left - right)
        rounded.append(float(Fraction(float(left)) - Fraction(float(right))))
    return tuple(exact), tuple(rounded)


def replay_window(trace, native, clock, ledgers, offset, rate):
    """Re-read every accepted interval and both archived magnetic means."""
    stream = RawLines(trace)
    start = Fraction(clock["start"])
    duration = Fraction(clock["duration"])
    ticks = clock["ticks"]
    steps = iter(ledgers)
    mean_drift = 0.
    elapsed = Fraction(0)
    tick = 0
    while row := stream.line():
        if not row.startswith(b"EVENT_STEP "):
            continue
        interval = next(steps, None)
        fields = row.split()
        require(interval is not None and len(fields) == 16, "original accepted interval inventory")
        before, after = map(int, fields[6:8])
        left = duration * Fraction(before, ticks)
        right = duration * Fraction(after, ticks)
        dt = Fraction(float(right - left))
        require(before == tick == interval["first"] < after == interval["last"] <= ticks
                and tuple(map(int, fields[4:6])) == (clock["bits"], ticks)
                and list(map(number, fields[12:])) ==
                [float(start + left), float(start + right), float(dt), .5 * float(dt)],
                "same accepted dyadic clock as the independent review")
        stages = event_stage_pair([stream.line().split(), stream.line().split()])
        require(stages == interval["stages"], "both independently reviewed magnetic means")
        mean_drift = max(mean_drift, *(math.dist(stage["mean"], GUIDE) / math.hypot(1., AMPLITUDE)
                                       for stage in stages.values()))
        offset = tuple(float(Fraction(value) + Fraction(float(dt * Fraction(component))))
                       for value, component in zip(offset, rate))
        elapsed += dt
        tick = after
    stream.finish(native)
    require(tick == ticks and next(steps, None) is None, "complete accepted clock")
    return offset, elapsed, mean_drift


def audit_chain(plan):
    wave, boost = plan["wave"], plan["boost"]
    require(wave in ("standing", "travelling") and type(boost) is int and boost in (0, 1, 2)
            and bool(plan["windows"]) and set(plan["family"]) == {"source", "binary", "catalog_sha256"},
            "registered deforming B01 frame and window inventory")
    label = f"{wave}-{boost}"
    offset = (0., 0., 0.)
    elapsed = Fraction(0)
    prior = gauge = None
    windows = []
    for window, entry in enumerate(plan["windows"], 1):
        stage, output, report, verified, parent = closed_frame(Path(entry["path"]), label, entry["job"])
        case = report["case"]
        require((case["wave"], case["window"], case["boost"]) == (wave, window, boost)
                and all(case[key] == value for key, value in plan["family"].items()),
                "same registered executable, case and frame through the chain")
        checkpoint = read_checkpoint((output / "checkpoint.bin").read_bytes(), case, include_gauge=True)
        require(checkpoint["time"] == report["clock"]["end"]
                and report["intervals"] == len(report["ledgers"]), "original checkpoint clock and ledger")
        if prior is None:
            require(parent is None and report["clock"]["start"] == 0., "original zero-time checkpoint chain")
            mode = case["args"][0]
            require(mode in RESOLVED_WINDOW_MODES, "registered resolved B01 profile")
            gauge = checkpoint["gauge"]
            exact_rate, rate = cross_rates(gauge["velocity"], gauge["guide"])
        else:
            require(parent is not None and parent["review_sha256"] == prior["review"]["sha256"]
                    and parent["checkpoint_sha256"] == prior["checkpoint"]["sha256"],
                    "the immediate independently reviewed checkpoint is the parent")
            saved = read_checkpoint((stage / "inputs/parent.bin").read_bytes(), case, include_gauge=True)
            require(saved["sha256"] == prior["checkpoint"]["sha256"]
                    and saved["gauge"]["offset"] == offset,
                    "restart retains the previously replayed gauge words")
        require(all(checkpoint["gauge"][key] == gauge[key] for key in ("guide", "velocity")),
                "the stored guide field and reference velocity stay fixed")
        review_frame(report, verified["review"], wave, boost, window, parent, mode)
        last_offset = offset
        with (output / "stdout.raw").open("rb") as trace:
            offset, duration, drift = replay_window(
                trace, read(output / "result.json"), report["clock"], report["ledgers"], offset, rate,
            )
        elapsed += duration
        require(struct.pack("<3d", *offset) == struct.pack("<3d", *checkpoint["gauge"]["offset"]),
                "checkpoint constant gauge differs from sequential binary64 replay")
        roundoff = max(abs(Fraction(v) - elapsed * slope) for v, slope in zip(offset, exact_rate))
        windows.append(dict(window=window, job=entry["job"], accepted_steps=report["intervals"],
                            end=checkpoint["time"], native_sha256=report["raw_sha256"],
                            checkpoint=verified["checkpoint"], review=verified["review"],
                            faces_born=sum(step["ledger"]["born"] for step in report["ledgers"]),
                            entering_offset=last_offset, accepted_offset=offset,
                            max_stage_normalized_mean_drift=drift, absolute_offset_roundoff=float(roundoff)))
        prior = verified
    return dict(schema="m2c-b01-deforming-gauge-replay-v1", wave=wave, boost=boost, family=plan["family"],
                guide=gauge["guide"], reference_velocity=gauge["velocity"], rounded_rate=rate,
                windows=windows, passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    result = audit_chain(read(args.plan))
    write(args.report, dict(plan=file_pin(args.plan), **result))


if __name__ == "__main__":
    main()
