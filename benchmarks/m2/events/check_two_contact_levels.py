"""Audit three complete two-contact traces and both adjacent refinement pairs."""
import argparse
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_two_contact_clock import digest, read_prefix, review
from compare_coupled_branches import ABSENT, exact
from review_certified_refinements import (
    LEVELS, check_branch_footer, compare_three, digesting_reader, refinement_knots, replay_branch,
    write_intervals,
)
from review_contact_path import require
from review_coupled_branch import contact_area, lift
from review_guarded_area import check_roots, error_bound
from s20_reference import encode, exact as word
from two_contacts import key, literal


def second_area(data, time):
    points = lift(data, time)
    return contact_area(points[5:10] + points[:5] + points[10:])


def check_sample(area, squared):
    tolerance = F(5, 100000)
    if squared:
        require(area > 0 and (1-tolerance)**2*squared <= area**2 <= (1+tolerance)**2*squared,
                "positive rounded-cloud second transient area")
    else:
        require(area == 0, "second transient absent on rounded cloud")


def replay_two(path, level, clock, data, report):
    initial, ticks, witnesses, windows = clock
    knots = refinement_knots(ticks, level, witnesses, windows)
    unit = word(data["dt"]) / ticks
    first, second = key(data, 0), key(data, 1)
    before = second_area(data, F(0))
    exposure = uncertainty = F(0)
    for step in replay_branch(path, knots, initial, data, unit, witnesses, first, report):
        after = second_area(data, step.right*unit)
        face = step.faces.get(second, ABSENT)
        start, end = face.old[-1], face.predicted[-1]
        check_sample(start, before)
        check_sample(end, after)
        area = (start + end)/2
        exposure += area*step.h
        uncertainty += area*abs(step.h-unit*(step.right-step.left))
        before = after
        yield step
    report.update(second_area_time=exposure, second_area_clock_bound=uncertainty)


def check_exposure(data, reference, decision, report):
    errors = []
    for i, label in enumerate(("de", "second")):
        ref = reference["areas"][i]
        face = key(data, i)
        require(ref["pair"] == [a.decode() for a in face[:2]] and ref["image"] == list(face[2])
                and F(ref["physical_dt"]) == word(data["dt"]), "area reference identity")
        component = dict(endpoints=reference["transient_bounds"][i], endpoint_positive=[False, False],
                         tick=decision["target_ticks"][i])
        root = check_roots(component, word(data["dt"]), decision["ticks"])
        require(root["passed"], "contact root uncertainty")
        lo, hi = map(F, ref["area_time"])
        errors.append(error_bound(lo, hi, report[label+"_area_time"], report[label+"_area_clock_bound"]))
    return errors


def trends(pairs):
    require(len(pairs) == 2, "two successive resolution comparisons")
    states = [p["state"] for p in pairs]
    gas = [max(state["gas_l1"]) for state in states]
    field = [state["field_vector_l1"] for state in states]
    return dict(max_channel_gas_l1=gas, magnetic_vector_l1=field,
                decreasing=gas[1] < gas[0] and field[1][1] < field[0][0])


def extract(folder, decision, data, level, output):
    receipt = json.loads((folder/"native.json").read_bytes())
    registered = decision["native"]
    require(receipt["params"] == ["--two-contacts", "--refine-event-level", str(level), *registered["params"][2:]]
            and receipt["level"] == level and type(receipt["status"]) is int and receipt["status"] == 0
            and receipt["steps"] == decision["schedules"][level]["intervals"]
            and all(receipt[k] == registered[k] for k in ("binary", "arguments", "clock"))
            and receipt["prefix"] == decision["prefix_sha256"], "same executable, motion and guarded clock")
    with (folder/"trace.raw").open("rb") as stream:
        initial, _, ticks, witnesses, _, windows, _ = read_prefix(stream, data)
        size = stream.tell()
        stream.seek(0)
        prefix = stream.read(size)
        require(digest(prefix) == decision["prefix_sha256"], "identical verified clock and initial state")
        accumulator = hashlib.sha256(prefix)
        line = digesting_reader(stream, accumulator)
        with output.open("xb") as target:
            footer = write_intervals(line, {level: target}).split()
        require(not line() and accumulator.hexdigest() == receipt["stdout"], "whole branch stream")
    return (initial, ticks, witnesses, windows), footer, receipt


def measure(folder, levels, binary):
    reference = json.loads((folder/"reference/reference.json").read_bytes())
    params = ["--two-contacts", "--certify-event-windows", "120000", "100000", "50000000", "128"]
    decision = review(folder, binary, params)
    require(encode(decision) == (folder/"review.json").read_bytes(), "same independent clock")
    data = literal()
    clock = None
    footers, origins = {}, {}
    metrics = {k: {} for k in LEVELS}
    with TemporaryDirectory() as tmp:
        streams = []
        for level in LEVELS:
            path = Path(tmp)/str(level)
            current, footers[level], origins[level] = extract(levels/f"L{level}", decision, data, level, path)
            require(clock is None or clock == current, "identical physical inputs")
            clock = current
            streams.append(replay_two(path, level, clock, data, metrics[level]))
        require(len({r["job"] for r in origins.values()}) == 3, "independent runs")
        words = clock[0].splitlines()[1].split()
        duration = word(data["dt"])
        scales = tuple(map(exact, words[5:])) + (exact(words[4]),) * 3 + (duration,)
        pairs = compare_three(streams, scales, duration / clock[1])
    for level, record in metrics.items():
        check_branch_footer(level, footers[level], record)
        record["relative_exposure_upper"] = check_exposure(data, reference, decision, record)
    endpoint = trends(pairs)
    finest = metrics[10]
    accepted = (all(p["exchanges"]["within_pair_tolerance"] and p["state"]["within_pair_tolerance"]
                    for p in pairs)
                and max(finest["relative_exposure_upper"]) <= F(1, 100)
                and finest["max_relative_corrector_sweep"] <= F(1, 10000))
    return dict(schema="m2c-two-contact-physical-review-v1", origins=origins, levels=metrics,
                pairs=pairs, endpoint=endpoint, tolerance_passed=accepted,
                decreasing_and_within_tolerance=accepted and endpoint["decreasing"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("clock", type=Path)
    cli.add_argument("levels", type=Path)
    cli.add_argument("binary_sha256")
    cli.add_argument("out", type=Path)
    args = cli.parse_args()
    result = measure(args.clock, args.levels, args.binary_sha256)
    with args.out.open("x") as f:
        json.dump(result, f, sort_keys=True, indent=2, allow_nan=False, default=str)
        f.write("\n")
    require(result["decreasing_and_within_tolerance"], "check the saved pair, exposure and endpoint decisions")
