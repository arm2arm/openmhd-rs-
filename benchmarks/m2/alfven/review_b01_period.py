"""Verify the complete deforming B01 Alfvén boost chains by limiter profile."""

import argparse
import json
from pathlib import Path
import re

from evolution_inputs import (RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_LIMITERS_CHECKPOINT_MODE, RESOLVED_WINDOW_MODES,
                              ROUNDED_CHART, ROUNDED_CHART_FIRST_WINDOW, ROUNDED_CHART_MIGRATION, sha)
from initial_geometry import require
from oblique_wave import END
from review_boost import checkpoint_workflow_id, deforming_pair


MANIFEST = "m2c-b01-resolved-face-period-input-v1"
SCHEMA = "m2c-b01-resolved-face-deforming-period-v1"
LIMITERS_MANIFEST = "m2c-b01-resolved-limiters-period-input-v1"
LIMITERS_SCHEMA = "m2c-b01-resolved-limiters-deforming-period-v1"
ROUNDED_MANIFEST = "m2c-b01-rounded-unit-limiters-period-input-v1"
ROUNDED_SCHEMA = "m2c-b01-rounded-unit-limiters-deforming-period-v1"
WAVES = ("standing", "travelling")
CAP = 128


def pinned_review(root, entry):
    require(set(entry) == {"path", "bytes", "sha256"} and type(entry["bytes"]) is int,
            "pinned independent window review")
    raw = (root / entry["path"]).read_bytes()
    require((len(raw), sha(raw)) == (entry["bytes"], entry["sha256"]), "independent window review bytes")
    return json.loads(raw)


def review_frame(report, entry, wave, boost, window, previous, first_mode=RESOLVED_FACE_CHECKPOINT_MODE):
    case = report["case"]
    mode = first_mode if window == 1 else RESOLVED_WINDOW_MODES[first_mode]
    require((case["wave"], case["mesh"], case["motion"], case["n"], case["threads"],
             case["cap_count"], case["event_level"], case["window"], case["boost"], case["args"][0])
            == (wave, "regular", "deforming", 8, 4, CAP, 8, window, boost, mode)
            and all(type(case[key]) is int for key in ("window", "boost", "event_level", "cap_count")),
            "registered resolved-face wave, frame and window")
    require(report["schema"] == "m2c-oblique-metric-checkpoint-review-v1" and report["passed"] is True,
            "successful independent physical review")
    clock, checkpoint = report["clock"], report["checkpoint"]
    start, stop, duration = clock["start"], clock["end"], clock["duration"]
    intervals = report["intervals"]
    require(0 <= start < stop <= END and 0 < duration <= END / CAP and start + duration == stop
            and (report["initial"]["time"], report["final"]["time"]) == (start, stop)
            and (checkpoint["time"], checkpoint["window"], checkpoint["level"]) == (stop, window, 8)
            and type(intervals) is int and intervals == clock["counts"]["8"] == len(report["ledgers"])
            and intervals >= 256 and type(checkpoint["bytes"]) is int and checkpoint["bytes"] > 0,
            "complete reviewed level-eight clock and endpoint")
    parent = case.get("parent_sha256")
    migration = report.get("parent_migration")
    chart = case.get("periodic_chart")
    require(chart is None or (chart == ROUNDED_CHART and first_mode == RESOLVED_LIMITERS_CHECKPOINT_MODE
                              and window >= ROUNDED_CHART_FIRST_WINDOW and previous is not None),
            "registered B01 periodic chart")
    require((migration is not None) == (chart == ROUNDED_CHART and window == ROUNDED_CHART_FIRST_WINDOW),
            "one checkpoint transition at the beginning of the rounded chart")
    if previous is None:
        require(start == 0. and parent is None and report.get("parent_sha256") is None
                and report.get("parent_review_sha256") is None and report["compulsory_face_samples"] == 3036,
                "original first window and compulsory face samples")
    else:
        old_case = previous.get("case", {})
        expected_parent = previous["checkpoint_sha256"]
        if migration is not None:
            require(old_case.get("periodic_chart") is None
                    and old_case["source"] != case["source"] and old_case["binary"] != case["binary"]
                    and isinstance(parent, str) and re.fullmatch(r"[0-9a-f]{64}", parent)
                    and parent != expected_parent
                    and migration == dict(schema=ROUNDED_CHART_MIGRATION,
                                          original_checkpoint_sha256=expected_parent, checkpoint_sha256=parent,
                                          original_source=old_case["source"], original_binary=old_case["binary"],
                                          source=case["source"], binary=case["binary"]),
                    "same previous checkpoint, original build and rounded build in the migration receipt")
            expected_parent = parent
        else:
            require(chart == old_case.get("periodic_chart"), "one periodic chart after the registered transition")
        require(start == previous["end"]
                and parent == report["parent_sha256"] == expected_parent
                and report["parent_review_sha256"] == previous["review_sha256"]
                and report["initial_snapshot_sha256"] == previous["snapshot_sha256"]
                and report["initial_gas"] == previous["initial_gas"],
                "contiguous window, pinned parent review and identical handoff")
    frame = dict(boost=boost, start=start, end=stop, intervals=intervals,
                 workflow=checkpoint_workflow_id(report["workflow"]), review_sha256=entry["sha256"],
                 raw_sha256=report["raw_sha256"], snapshot_sha256=report["snapshot_sha256"],
                 checkpoint_sha256=checkpoint["sha256"], initial_gas=report["initial_gas"])
    require(all(re.fullmatch(r"[0-9a-f]{64}", frame[name]) for name in
                ("raw_sha256", "snapshot_sha256", "checkpoint_sha256")),
            "original trace, snapshot and checkpoint identities")
    if migration is not None:
        frame["parent_migration"] = migration
    return frame


def measure(root, manifest):
    profile = manifest["schema"]
    require(profile in (MANIFEST, LIMITERS_MANIFEST, ROUNDED_MANIFEST) and set(manifest["waves"]) == set(WAVES),
            "both registered wave chains")
    first_mode, schema = {
        MANIFEST: (RESOLVED_FACE_CHECKPOINT_MODE, SCHEMA),
        LIMITERS_MANIFEST: (RESOLVED_LIMITERS_CHECKPOINT_MODE, LIMITERS_SCHEMA),
        ROUNDED_MANIFEST: (RESOLVED_LIMITERS_CHECKPOINT_MODE, ROUNDED_SCHEMA),
    }[profile]
    families = {}
    used = {key: set() for key in ("workflow", "review_sha256", "raw_sha256", "checkpoint_sha256")}
    reduced = {}
    for wave in WAVES:
        windows = manifest["waves"][wave]
        require(isinstance(windows, list) and bool(windows), "nonempty wave chain")
        previous = [None] * 3
        summaries = []
        for window, entries in enumerate(windows, 1):
            require(isinstance(entries, list) and len(entries) == 3, "base frame and both registered boosts")
            reports = [pinned_review(root, entry) for entry in entries]
            frames = [
                review_frame(report, entry, wave, boost, window, parent, first_mode)
                for boost, (report, entry, parent) in enumerate(zip(reports, entries, previous))
            ]
            for report, frame in zip(reports, frames):
                case = report["case"]
                rounded = profile == ROUNDED_MANIFEST and window >= ROUNDED_CHART_FIRST_WINDOW
                chart = case.get("periodic_chart")
                require(chart == (ROUNDED_CHART if rounded else None), "selected period chart at this window")
                source = {key: case[key] for key in ("source", "binary", "catalog_sha256")}
                if chart not in families:
                    require(re.fullmatch(r"[0-9a-f]{40}", source["source"])
                            and all(re.fullmatch(r"[0-9a-f]{64}", source[key])
                                    for key in ("binary", "catalog_sha256")), "frozen source and input identities")
                    families[chart] = source
                require(source == families[chart]
                        and source["catalog_sha256"] == families[None]["catalog_sha256"],
                        "one executable and source per chart and one catalog across the matrix")
                for key, values in used.items():
                    require(frame[key] not in values, "distinct native windows and independent reviews")
                    values.add(frame[key])
            pairs = [deforming_pair(reports[0], reports[boost]) for boost in (1, 2)]
            summaries.append(dict(
                window=window, start=frames[0]["start"], end=frames[0]["end"],
                frames=[{k: v for k, v in frame.items() if k != "initial_gas"} for frame in frames],
                comparisons=[dict(boost=pair["boost"], passed=pair["passed"],
                                  maximum_normalized_L1=max(row["maximum_normalized_L1"] for row in pair["snapshots"]),
                                  maximum_geometry=max(row["maximum_geometry"] for row in pair["snapshots"]),
                                  maximum_scaled_mean_difference=max(pair["scaled_mean_difference"]))
                             for pair in pairs],
            ))
            previous = [dict(frame, case=report["case"]) for frame, report in zip(frames, reports)]
        reduced[wave] = dict(last_time=summaries[-1]["end"], windows=summaries)
    complete = all(row["last_time"] == END for row in reduced.values())
    comparisons = [pair for row in reduced.values() for window in row["windows"] for pair in window["comparisons"]]
    result = dict(schema=schema, **families[None], waves=reduced, native_windows=len(used["workflow"]),
                pair_comparisons=len(comparisons), complete=complete,
                passed=complete and all(row["passed"] for row in comparisons),
                whole_B01=False, whole_C02=False,
                maximum_normalized_L1=max(row["maximum_normalized_L1"] for row in comparisons),
                maximum_geometry=max(row["maximum_geometry"] for row in comparisons),
                maximum_scaled_mean_difference=max(row["maximum_scaled_mean_difference"] for row in comparisons))
    if ROUNDED_CHART in families:
        result["rounded_chart_family"] = families[ROUNDED_CHART]
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raw = args.manifest.read_bytes()
    result = measure(args.manifest.parent, json.loads(raw))
    result["manifest_sha256"] = sha(raw)
    with args.output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
