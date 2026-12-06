"""Replay the accepted constant-gauge update through a deforming B01 chain."""

import argparse
from fractions import Fraction
import math
from pathlib import Path
import struct

from advance_b01_slurm import closed_case, closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import RESOLVED_WINDOW_MODES, ROUNDED_CHART, ROUNDED_CHART_FIRST_WINDOW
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


def accumulate_offset(offset, rate, dt):
    return tuple(float(Fraction(value) + Fraction(float(dt * Fraction(component))))
                 for value, component in zip(offset, rate))


def mean_error(stages):
    return max(math.dist(stage["mean"], GUIDE) / math.hypot(1., AMPLITUDE) for stage in stages.values())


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
        mean_drift = max(mean_drift, mean_error(stages))
        offset = accumulate_offset(offset, rate, dt)
        elapsed += dt
        tick = after
    stream.finish(native)
    require(tick == ticks and next(steps, None) is None, "complete accepted clock")
    return offset, elapsed, mean_drift


def replay_reviewed_ledger(clock, ledgers, offset, rate):
    """Reconstruct previously audited clock and gauge words from the sealed ledger."""
    duration, ticks = Fraction(clock["duration"]), clock["ticks"]
    elapsed, mean_drift, tick = Fraction(0), 0., 0
    for interval in ledgers:
        before, after = interval["first"], interval["last"]
        require(before == tick < after <= ticks, "continuous previously audited clock")
        dt = Fraction(float(duration * Fraction(after - before, ticks)))
        offset = accumulate_offset(offset, rate, dt)
        elapsed += dt
        mean_drift = max(mean_drift, mean_error(interval["stages"]))
        tick = after
    require(tick == ticks, "complete previously audited clock")
    return offset, elapsed, mean_drift


def reviewed_prefix(plan, prefix):
    plan_path, report_path, expected = prefix
    require(file_pin(report_path) == expected, "the exact accepted prefix review bytes")
    report, original = read(report_path), read(plan_path)
    count = len(report["windows"])
    schema = ("m2c-b01-rounded-chart-gauge-replay-v1" if "rounded_family" in plan
              else "m2c-b01-deforming-gauge-replay-v1")
    require(0 < count <= len(plan["windows"]) and report["passed"] is True and report["schema"] == schema
            and report["plan"] == file_pin(plan_path) and original == dict(plan, windows=plan["windows"][:count])
            and all(report[key] == plan[key] for key in ("wave", "boost", "family"))
            and report.get("rounded_family") == plan.get("rounded_family"), "the same accepted prefix and frame")
    return report["windows"]


def audit_chain(plan, *, prefix=None):
    wave, boost = plan["wave"], plan["boost"]
    family = plan["family"]
    rounded = plan.get("rounded_family")
    require(wave in ("standing", "travelling") and type(boost) is int and boost in (0, 1, 2)
            and bool(plan["windows"]) and set(family) == {"source", "binary", "catalog_sha256"},
            "registered deforming B01 frame and window inventory")
    if rounded is not None:
        require(set(rounded) == set(family) and rounded["catalog_sha256"] == family["catalog_sha256"]
                and all(rounded[key] != family[key] for key in ("source", "binary"))
                and len(plan["windows"]) >= ROUNDED_CHART_FIRST_WINDOW,
                "one rounded-chart build and the original catalog after the checkpoint transition")
    reviewed = [] if prefix is None else reviewed_prefix(plan, prefix)
    label = f"{wave}-{boost}"
    offset = (0., 0., 0.)
    elapsed = Fraction(0)
    prior = gauge = None
    windows = []
    for window, entry in enumerate(plan["windows"], 1):
        if "case_directory" in entry:
            require(set(entry) == {"case_directory", "job"}, "exact original external frame locator")
            source = closed_case(Path(entry["case_directory"]), entry["job"])
        else:
            require(set(entry) == {"path", "job"}, "exact original frame locator")
            source = closed_frame(Path(entry["path"]), label, entry["job"])
        stage, output, report, verified, parent = source
        case = report["case"]
        use_rounded = rounded is not None and window >= ROUNDED_CHART_FIRST_WINDOW
        expected = rounded if use_rounded else family
        require((case["wave"], case["window"], case["boost"]) == (wave, window, boost)
                and case.get("periodic_chart") == (ROUNDED_CHART if use_rounded else None)
                and all(case[key] == value for key, value in expected.items()),
                "same registered executable, chart, case and frame through the chain")
        checkpoint = read_checkpoint((output / "checkpoint.bin").read_bytes(), case, include_gauge=True)
        require(checkpoint["time"] == report["clock"]["end"]
                and report["intervals"] == len(report["ledgers"]), "original checkpoint clock and ledger")
        if prior is None:
            require(parent is None and report["clock"]["start"] == 0., "original zero-time checkpoint chain")
            mode = case["args"][0]
            require(mode in RESOLVED_WINDOW_MODES, "registered resolved B01 profile")
            gauge = checkpoint["gauge"]
            exact_rate, rate = cross_rates(gauge["velocity"], gauge["guide"])
        review_frame(report, verified["review"], wave, boost, window, parent, mode)
        if prior is not None:
            require(parent is not None and parent["review_sha256"] == prior["review"]["sha256"]
                    and parent["checkpoint_sha256"] == prior["checkpoint"]["sha256"],
                    "the immediate independently reviewed checkpoint is the parent")
            saved = read_checkpoint((stage / "inputs/parent.bin").read_bytes(), case, include_gauge=True)
            require(saved["sha256"] == report["parent_sha256"] and saved["gauge"]["offset"] == offset
                    and all(saved["gauge"][key] == gauge[key] for key in ("guide", "velocity")),
                    "restart retains the previously replayed gauge words")
        require(all(checkpoint["gauge"][key] == gauge[key] for key in ("guide", "velocity")),
                "the stored guide field and reference velocity stay fixed")
        last_offset = offset
        if window <= len(reviewed):
            offset, duration, drift = replay_reviewed_ledger(report["clock"], report["ledgers"], offset, rate)
        else:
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
        if "parent_migration" in report:
            windows[-1]["parent_migration"] = report["parent_migration"]
        if window <= len(reviewed):
            archived = reviewed[window - 1]
            expected = dict(archived, entering_offset=tuple(archived["entering_offset"]),
                            accepted_offset=tuple(archived["accepted_offset"]))
            require(windows[-1] == expected, "the protected previously audited window")
        prior = verified
    result = dict(schema="m2c-b01-deforming-gauge-replay-v1", wave=wave, boost=boost, family=family,
                  guide=gauge["guide"], reference_velocity=gauge["velocity"], rounded_rate=rate,
                  windows=windows, passed=True)
    if rounded is not None:
        result.update(schema="m2c-b01-rounded-chart-gauge-replay-v1", rounded_family=rounded)
    if prefix is not None:
        result["reviewed_prefix"] = dict(plan=file_pin(prefix[0]), report=prefix[2], windows=len(reviewed))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    result = audit_chain(read(args.plan))
    write(args.report, dict(plan=file_pin(args.plan), **result))


if __name__ == "__main__":
    main()
