"""Verify the complete deforming B01 Alfvén boost chains by limiter profile."""

import argparse
import json
from pathlib import Path
import re

from evolution_inputs import RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_LIMITERS_CHECKPOINT_MODE, RESOLVED_WINDOW_MODES, sha
from initial_geometry import require
from oblique_wave import END
from review_boost import checkpoint_workflow_id, deforming_pair


MANIFEST = "m2c-b01-resolved-face-period-input-v1"
SCHEMA = "m2c-b01-resolved-face-deforming-period-v1"
LIMITERS_MANIFEST = "m2c-b01-resolved-limiters-period-input-v1"
LIMITERS_SCHEMA = "m2c-b01-resolved-limiters-deforming-period-v1"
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
    if previous is None:
        require(start == 0. and parent is None and report.get("parent_sha256") is None
                and report.get("parent_review_sha256") is None and report["compulsory_face_samples"] == 3036,
                "original first window and compulsory face samples")
    else:
        require(start == previous["end"]
                and parent == report["parent_sha256"] == previous["checkpoint_sha256"]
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
    return frame


def measure(root, manifest):
    profile = manifest["schema"]
    require(profile in (MANIFEST, LIMITERS_MANIFEST) and set(manifest["waves"]) == set(WAVES),
            "both registered wave chains")
    first_mode, schema = (
        (RESOLVED_LIMITERS_CHECKPOINT_MODE, LIMITERS_SCHEMA) if profile == LIMITERS_MANIFEST
        else (RESOLVED_FACE_CHECKPOINT_MODE, SCHEMA)
    )
    family = None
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
                source = {key: case[key] for key in ("source", "binary", "catalog_sha256")}
                if family is None:
                    require(re.fullmatch(r"[0-9a-f]{40}", source["source"])
                            and all(re.fullmatch(r"[0-9a-f]{64}", source[key])
                                    for key in ("binary", "catalog_sha256")), "frozen source and input identities")
                    family = source
                require(source == family, "one executable, source and catalog across the matrix")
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
            previous = frames
        reduced[wave] = dict(last_time=summaries[-1]["end"], windows=summaries)
    complete = all(row["last_time"] == END for row in reduced.values())
    comparisons = [pair for row in reduced.values() for window in row["windows"] for pair in window["comparisons"]]
    return dict(schema=schema, **family, waves=reduced, native_windows=len(used["workflow"]),
                pair_comparisons=len(comparisons), complete=complete,
                passed=complete and all(row["passed"] for row in comparisons),
                whole_B01=False, whole_C02=False,
                maximum_normalized_L1=max(row["maximum_normalized_L1"] for row in comparisons),
                maximum_geometry=max(row["maximum_geometry"] for row in comparisons),
                maximum_scaled_mean_difference=max(row["maximum_scaled_mean_difference"] for row in comparisons))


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
