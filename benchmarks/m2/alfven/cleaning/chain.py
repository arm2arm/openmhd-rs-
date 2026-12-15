"""Bind cleaning replays to the native windows verified by the B01 gauge reader."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import sys

from archive import BUILDS, CASES, DEFAULT, reduce_rows
from replay import require, sha

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "scripts"))
from check_b01_extension import LABELS, SERIES, verified_prefix


def cases(frames, window, previous):
    require(type(window) is int and 37 <= window <= 128 and
            set(frames) == set(previous) == set(LABELS), "window or frame inventory")
    records = {}
    for label in LABELS:
        frame = frames[label]
        wave, boost = label.split("-")
        rows = frame["windows"]
        require((frame["wave"], frame["boost"]) == (wave, int(boost)) and len(rows) >= window,
                "frame identity or coverage")
        row = rows[window - 1]
        parent = previous[label]
        require(row["window"] == window and row["parent_checkpoint"] == parent["checkpoint"]
                and row["checkpoint"]["bytes"] == 82500, "wrong window or parent")
        records[label] = dict(window=window, job=row["job"], catalog=parent["catalog"],
                              parent=parent["checkpoint"], checkpoint=row["checkpoint"]["sha256"],
                              native=row["native_sha256"], intervals=row["accepted_steps"])
    return records


def manifest(through):
    frames, _ = verified_prefix(through)
    data = (DEFAULT / "cases.json").read_bytes()
    require(sha(data) == CASES, "original case list")
    prior = json.loads(data)
    for window in range(37, through + 1):
        prior = cases(frames, window, prior)
        yield window, prior, frames


def compare(case, label, packets, ticks):
    left, right = packets
    require(set(left) == {"record", "intervals"} and set(right) == {"record", "intervals", "fit"}
            and right["fit"] == "fixed-order-normal-equations", "two independent fits")
    record = left["record"]
    require(record == right["record"] and record["matched"] is True and record["name"] == label
            and re.fullmatch("[1-9][0-9]*", record["job"]) and math.isfinite(record["seconds"])
            and record["seconds"] > 0, "native receipt")
    hashes = record["hashes"]
    require(set(hashes) == {"binary", "fingerprint", "parent", "native", "checkpoint",
                            "predictors", "comparison_native", "comparison_checkpoint"}
            and hashes["binary"] == BUILDS["current"][4]
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in hashes.values())
            and all(hashes[k] != case[k] for k in ("parent", "native", "checkpoint"))
            and all(hashes["comparison_" + k] == case[k] for k in ("native", "checkpoint")),
            "instrumented native stream or endpoint differs")
    controls = []
    for packet in packets:
        rows = packet["intervals"]
        result = reduce_rows(rows, case["intervals"])
        require([[r["first"], r["last"]] for r in rows] == [r[:2] for r in ticks],
                "different native ticks")
        require(min(r["phi_span"] for r in rows) > 0, "constant scalar")
        require(all(result["distinguishes"][k] for k in ("omit_divergence", "omit_damping")),
                "insensitive to missing divergence or damping")
        controls.append(result)
    require(controls[0]["distinguishes"] == controls[1]["distinguishes"], "control disagreement")
    for a, b in zip(left["intervals"], right["intervals"], strict=True):
        require(all(a[k] == b[k] for k in ("lost", "gained", "volume_change", "phi_span")),
                "different accepted geometry")
    return dict(job=record["job"], svd=controls[0], ordered=controls[1])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("through", type=int, choices=[k for k in SERIES if k > 36])
    args = cli.parse_args()
    for window, data, _ in manifest(args.through):
        folder = args.root / str(window)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "cases.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
