"""Recompute the two-contact decisions from compact, independently replayed ledgers."""

from fractions import Fraction as F
import hashlib
import json
import math
from pathlib import Path
import re

from check_two_contact_levels import check_exposure, trends
from compare_coupled_branches import LIMIT
from review_contact_path import require
from two_contacts import literal


ROOT = Path(__file__).resolve().parents[3]/"tests/reference/m2c_oblique_wave"
FOLDER = ROOT/"two-contact-physical-20261215"
CLOCK = ROOT/"two-contact-clock-20261215"/"review.json"
JOBS = {8: "3069", 9: "3068", 10: "3067"}
DECISION = "1aabc3e9fc7976b7474f0b5e05a2f781c9189baefaa3a4c11298cc42370c4082"
EARLY = {
    "L10.json": "4d4088c5d00f31bc781824710968e12f35855ef78f9e16abe385f471584bf60a",
    "L8.json": "5948c412ebdc9b9e37d70c55bea21b2c81d013c8755d2564348912c83c623c27",
    "L9.json": "4600becc6a13cdd20208a0175b0b50c3b32e03ec4308c3d3b63f6158fae3358d",
    "adjacent89.json": "dbb0137fc87e2fb7d2042930706d9d6a1a1f32287afa2b80eea49b1e9967df0f",
}


def pinned(path, digest):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == digest, "changed " + path.name)
    return json.loads(data)


def inputs():
    clock = json.loads(CLOCK.read_bytes())
    require(clock["clock_verified"] is True and clock["target_ticks"] == [349525, 350549]
            and clock["initial"]["cells"] == 128 and clock["components"] == 1066,
            "registered two-contact clock")
    reference = pinned(FOLDER/"reference.json", clock["inputs"]["reference"])
    return clock, reference


def ratio(value):
    require(type(value) is str and re.fullmatch(r"-?\d+(?:/[1-9]\d*)?", value),
            "expected exact rational")
    return F(value)


def bounds(words, signed=False):
    require(len(words) == 2, "interval endpoints")
    lo, hi = map(ratio, words)
    require(lo <= hi and (signed or lo >= 0), "invalid interval")
    return lo, hi


def level_result(level, receipt, row, clock, reference):
    origin = clock["native"]
    count = clock["schedules"][str(level)]["intervals"]
    require(receipt["job"] == JOBS[level] and receipt["level"] == level
            and type(receipt["status"]) is int and receipt["status"] == 0
            and receipt["params"] == ["--two-contacts", "--refine-event-level",
                                      str(level), *origin["params"][2:]]
            and all(receipt[k] == origin[k] for k in ("binary", "arguments", "clock"))
            and receipt["prefix"] == clock["prefix_sha256"]
            and re.fullmatch("[a-f0-9]{64}", receipt["stdout"])
            and 0 < receipt["seconds"] < math.inf, "level identity")
    require(row["intervals"] == receipt["steps"] == count and row["end_tick"] == clock["ticks"],
            "level clock")
    for name, limit in (("max_scaled_face_exchange_error", 2.e-12),
                        ("max_relative_volume_error", 1.e-12),
                        ("max_scaled_cell_reconstruction_error", 2.e-12)):
        require(type(row[name]) in (int, float) and 0 <= row[name] <= limit, name)
    measured = {f"{k}_area_{suffix}": ratio(row[f"{k}_area_{suffix}"])
                for k in ("de", "second") for suffix in ("time", "clock_bound")}
    exposure = check_exposure(literal(), reference, clock, measured)
    require(exposure == list(map(ratio, row["relative_exposure_upper"])), "contact exposure")
    sweep = ratio(row["max_relative_corrector_sweep"])
    require(sweep >= 0, "negative sweep")
    return dict(exposure=exposure, sweep=sweep, intervals=count)


def exchange_result(exchange):
    counts = exchange["counts"]
    require(counts["face_bins"] > 0 and min(counts["coarse_only"], counts["fine_only"]) >= 0
            and counts["coarse_only"]+counts["fine_only"] <= counts["face_bins"], "face bins")
    s = exchange["scaled"]
    intervals = {}
    for kind in ("signed", "absolute_net", "coarse_clock_bound", "fine_clock_bound",
                 "exact_tag_signed", "exact_tag_absolute_net", "coarse_signed_clock_bias",
                 "fine_signed_clock_bias", "gcl"):
        require(len(s[kind]) == (8 if kind == "gcl" else 9), "channel count")
        intervals[kind] = [bounds(v, kind.endswith("_bias")) for v in s[kind]]
    maxima = {}
    for k in ("signed", "absolute_net"):
        # The last channel measures area. The two physical contact
        # integrals have their own acceptance test.
        upper = [v[1]+a[1]+b[1] for v, a, b in zip(intervals[k], intervals["coarse_clock_bound"],
                                                    intervals["fine_clock_bound"])]
        require(upper == list(map(ratio, s[k+"_with_clock_upper"])), "clock allowance")
        maxima[k] = max(upper[:8])
    require(exchange["within_pair_tolerance"] is (max(maxima.values()) <= LIMIT),
            "exchange verdict")
    return maxima


def state_result(state):
    result = {}
    for name, count in (("gas_l1", 5), ("gas_max", 5), ("field_l1", 3), ("field_max", 3)):
        values = list(map(ratio, state[name]))
        require(len(values) == count and min(values) >= 0, "state components")
        result[name] = values
    for name in ("field_vector_l1", "field_vector_max"):
        result[name] = list(bounds(state[name]))
    peak = max(max(row) for row in result.values())
    require(state["within_pair_tolerance"] is (peak <= LIMIT), "state verdict")
    return result


def compare(pair):
    return dict(exchanges=exchange_result(pair["exchanges"]), state=state_result(pair["state"]))


def first_pair():
    clock, reference = inputs()
    levels = {}
    for level in (8, 9):
        name = f"L{level}.json"
        data = pinned(FOLDER/name, EARLY[name])
        levels[level] = level_result(level, data["origin"], data["metrics"], clock, reference)
        require(data["intervals"] == levels[level]["intervals"] and data["level"] == level,
                "partial identity")
    first = pinned(FOLDER/"adjacent89.json", EARLY["adjacent89.json"])
    require(first["levels"] == [8, 9] and first["convergence_claim"] is False, "partial scope")
    return levels, compare(first)


def verdict(raw, clock, reference):
    require(set(raw) == {"schema", "origins", "levels", "pairs", "tolerance_passed", "endpoint",
                         "decreasing_and_within_tolerance"}
            and raw["schema"] == "m2c-two-contact-physical-review-v1"
            and set(raw["origins"]) == set(raw["levels"]) == {"8", "9", "10"}
            and len(raw["pairs"]) == 2, "three complete levels")
    levels = {n: level_result(n, raw["origins"][str(n)], raw["levels"][str(n)], clock, reference)
              for n in JOBS}
    require(len({r["stdout"] for r in raw["origins"].values()}) == 3, "repeated stream")
    pairs = [compare(row) for row in raw["pairs"]]
    early, first = first_pair()
    require(all(levels[i] == early[i] for i in early) and pairs[0] == first, "changed first pair")
    for n in JOBS:
        name = f"L{n}.json"
        independent = pinned(FOLDER/name, EARLY[name])
        require(independent["level"] == n and independent["intervals"] == levels[n]["intervals"]
                and raw["origins"][str(n)] == independent["origin"]
                and raw["levels"][str(n)] == independent["metrics"], "different replay")
    prior = pinned(FOLDER/"adjacent89.json", EARLY["adjacent89.json"])
    require(all(prior[k] == raw["pairs"][0][k] for k in ("exchanges", "state")),
            "different first comparison")
    endpoint = trends(pairs)
    require(json.loads(json.dumps(endpoint, default=str)) == raw["endpoint"], "endpoint trend")
    passed = all(row[k]["within_pair_tolerance"] for row in raw["pairs"]
                 for k in ("exchanges", "state"))
    passed = passed and max(levels[10]["exposure"]) <= F(1, 100) and levels[10]["sweep"] <= LIMIT
    require(raw["tolerance_passed"] is passed and raw["decreasing_and_within_tolerance"] is
            (passed and endpoint["decreasing"]), "overall verdict")
    return levels, pairs, endpoint


def check():
    raw = pinned(FOLDER/"decision.json", DECISION)
    levels, pairs, endpoint = verdict(raw, *inputs())
    require(raw["decreasing_and_within_tolerance"], "registered trajectory")
    return dict(intervals=[row["intervals"] for row in levels.values()],
                finest_exposure=list(map(float, levels[10]["exposure"])),
                exchanges=[float(max(row["exchanges"].values())) for row in pairs],
                gas=list(map(float, endpoint["max_channel_gas_l1"])),
                field=[float(row[1]) for row in endpoint["magnetic_vector_l1"]])


if __name__ == "__main__":
    print(json.dumps(check(), sort_keys=True, allow_nan=False))
