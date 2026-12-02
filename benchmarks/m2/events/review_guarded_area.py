"""Check the area exposure of the guarded D–E face against its certified integral."""

import argparse
from fractions import Fraction as F
import hashlib
import json
from pathlib import Path
import struct


FILES = ("selection.json", "literal.json", "area.json", "clock.json", "refinements.json")
LEVELS = ("8", "9", "10")


def require(condition, label):
    if not condition:
        raise ValueError(label)


def error_bound(lo, hi, area, clock):
    require(0 < lo <= hi and area >= 0 and clock >= 0, "positive area enclosure and clock bound")
    return (max(abs(area - lo), abs(area - hi)) + clock) / lo


def check_roots(component, duration, ticks):
    (alo, ahi), (blo, bhi) = [tuple(map(F, bounds)) for bounds in component["endpoints"]]
    tick = F(component["tick"], ticks)
    require(component["endpoint_positive"] == [False, False]
            and 0 <= alo <= ahi < tick < blo <= bhi <= 1, "strict interior D–E witness")
    width = duration * (blo - ahi)
    limit = min(duration / 10**10, width / 10**8)
    root_error = duration * max(ahi - alo, bhi - blo)
    return dict(width_lower=str(width), max_root_bracket=str(root_error),
                limit=str(limit), passed=root_error <= limit)


def compare(folder):
    pins = json.loads((folder / "origins.json").read_bytes())
    bodies = {name: (folder / name).read_bytes() for name in FILES}
    require(pins["sha256"] == {name: hashlib.sha256(body).hexdigest() for name, body in bodies.items()},
            "exact observed reference and stage records")
    selection, literal, reference, clock, replay = (json.loads(bodies[name]) for name in FILES)
    dt = F(struct.unpack(">d", bytes.fromhex(literal["dt"]))[0])
    require(dt > 0 and literal["periodic"] and literal["t0"] == "0000000000000000"
            and set(selection["literal"]) == set(literal)
            and all(selection["literal"][key] == value for key, value in literal.items()
                    if key != "field_parameters")
            and selection["original_literal"] == reference["payload_sha256"] == pins["sha256"]["literal.json"]
            and reference["schema"] == "s20-de-time-integrated-area-v1"
            and F(reference["physical_dt"]) == dt, "same exact periodic trajectory and units")
    require(clock["schema"] == "m2c-single-moving-site-clock-review-v1"
            and clock["coverage_passed"] is True
            and replay["schema"] == "m2c-certified-separate-refinement-replay-v1"
            and replay["declared_witnesses_replayed"] is True
            and replay["declared_witness_components"] == clock["rounded_witnesses"] == len(clock["components"])
            and set(clock["schedules"]) == set(replay["levels"]) == set(LEVELS)
            and clock["origins"]["selection_sha256"] == replay["origins"]["selection_sha256"] ==
                pins["sha256"]["selection.json"]
            and clock["origins"]["clock_replay"] == replay["origins"]["clock_replay"]
            and clock["origins"]["native"] == replay["origins"]["clock_native"],
            "independent coverage and actual stages of the same original clock")
    key = [*reference["pair"], reference["image"]]
    component, = [item for item in clock["components"] if item["face"] == key]
    root = check_roots(component, dt, replay["ticks"])
    lo, hi = map(F, reference["area_time"])
    root_contribution = F(reference["root_contribution_upper"])
    require(0 < lo <= hi and 0 <= root_contribution <= hi - lo, "certified positive area uncertainty")
    reference_ok = (hi - lo <= lo / 1000 and root_contribution <= lo / 10000)
    levels = {}
    for level in LEVELS:
        row = replay["levels"][level]
        require(row["end_tick"] == replay["ticks"] and row["intervals"] == clock["schedules"][level]["intervals"],
                "whole branch at the prescribed level")
        observed, rounding = (F(row[k]) for k in ("de_area_time", "de_area_clock_bound"))
        relative = error_bound(lo, hi, observed, rounding)
        levels[level] = dict(area_time=str(observed), clock_bound=str(rounding),
                             scaled_error_upper=str(relative), relative_area_passed=relative <= F(1, 100))
    return dict(schema="m2c-guarded-de-area-review-v1", origins=pins, face=key,
                independent_root=root, reference_area=reference["area_time"],
                reference_uncertainty_passed=reference_ok, levels=levels,
                area_and_coverage_passed=root["passed"] and reference_ok and levels["10"]["relative_area_passed"],
                coupled_pair_gates_passed=replay["complete_paired_stage_replay_passed"],
                full_C02_qualified=False)


def control():
    require(error_bound(F(100), F(101), F(100), F(0)) == F(1, 100), "inclusive finest relative bound")
    require(error_bound(F(100), F(101), F(100), F(1, 1000)) > F(1, 100), "rounding increases the bound")
    component = dict(endpoints=[["1/4"] * 2, ["3/4"] * 2], tick=4, endpoint_positive=[False, False])
    require(check_roots(component, F(1, 10), 8)["passed"], "interior exact roots")
    component["endpoints"][0][1] = "1/3"
    require(not check_roots(component, F(1, 10), 8)["passed"], "overwide root bracket")
    return dict(passed=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("packet", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--control", action="store_true")
    opts = parser.parse_args()
    result = control() if opts.control else compare(opts.packet)
    with opts.output.open("x", encoding="utf-8") as file:
        json.dump(result, file, sort_keys=True, indent=2, allow_nan=False)
        file.write("\n")


if __name__ == "__main__":
    main()
