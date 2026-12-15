"""Bind cleaning replays to the native windows verified by the B01 gauge reader."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import sys

from archive import BUILDS, CASES, DEFAULT, check, check_ordered, reduce_rows, reduce_start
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
    return _compare(case, label, packets, ticks, False)


def compare_start(case, label, packets, ticks):
    result = measure_start(case, label, packets, ticks)
    for method in ("svd", "ordered"):
        require_sensitive(result[method])
    return result


def require_sensitive(result):
    require(all(result["distinguishes"][k] for k in ("omit_divergence", "omit_damping")),
            "insensitive to missing divergence or damping")


def measure_start(case, label, packets, ticks):
    """Report W1 controls even when the registered sensitivity check fails."""
    require(type(case["window"]) is int and case["window"] == 1 and case["parent"] is None,
            "only W1 starts from the catalogue")
    return _compare(case, label, packets, ticks, True)


def _compare(case, label, packets, ticks, initial):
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
            and hashes["fingerprint"] == "2e23a4e4554d736670ad2b363426af73d7560969b8bbf50a395dd386bfbdfe87"
            and all(re.fullmatch("[0-9a-f]{64}", s) for k, s in hashes.items() if k != "parent")
            and (hashes["parent"] is None if initial else
                 isinstance(hashes["parent"], str) and re.fullmatch("[0-9a-f]{64}", hashes["parent"])
                 and hashes["parent"] != case["parent"])
            and all(hashes[k] != case[k] for k in ("native", "checkpoint"))
            and all(hashes["comparison_" + k] == case[k] for k in ("native", "checkpoint")),
            "instrumented native stream or endpoint differs")
    controls = []
    for packet in packets:
        rows = packet["intervals"]
        result = (reduce_start if initial else reduce_rows)(rows, case["intervals"])
        require([[r["first"], r["last"]] for r in rows] == [r[:2] for r in ticks],
                "different native ticks")
        if not initial:
            require_sensitive(result)
        controls.append(result)
    require(controls[0]["distinguishes"] == controls[1]["distinguishes"], "control disagreement")
    # Keep the paired check strict on cluster Python versions before 3.10.
    require(len(left["intervals"]) == len(right["intervals"]) == len(ticks), "unequal interval counts")
    for a, b in zip(left["intervals"], right["intervals"]):
        require(all(a[k] == b[k] for k in ("lost", "gained", "volume_change", "phi_span")),
                "different accepted geometry")
    return dict(job=record["job"], svd=controls[0], ordered=controls[1])


def series(root, through, previous=()):
    """Map each window to one explicit archive. Never search for a missing packet."""
    start = 36
    paths, decisions = {}, {}
    for folder in previous:
        decision = json.loads((folder/"verification.json").read_bytes())
        end = decision["through"]
        require(type(end) is int and end in SERIES and start < end < through
                and decision["first"] == 37 and decision["full_period"] is False,
                "previous archives must be contiguous and in order")
        paths.update({i: folder/str(i) for i in range(start+1, end+1)})
        decisions[end] = decision
        start = end
    paths.update({i: root/str(i) for i in range(start+1, through+1)})
    return paths, decisions


def measure_window(folder, window, data, frames, parents, jobs):
    """Advance the six recorder links only using independently registered inputs."""
    require(json.loads((folder / "cases.json").read_bytes()) == data, "different registered inputs")
    results = {}
    for label in LABELS:
        raw = [(folder / f"{label}-{method}.json.gz").read_bytes() for method in ("svd", "ordered")]
        packets = [json.loads(gzip.decompress(payload)) for payload in raw]
        clock = frames[label]["windows"][window-1]["intervals"]
        result = compare(data[label], label, packets, clock)
        hashes = packets[0]["record"]["hashes"]
        require(result["job"] not in jobs and hashes["parent"] == parents[label],
                "duplicate run or disconnected recorder checkpoint")
        jobs.add(result["job"])
        parents[label] = hashes["checkpoint"]
        results[label] = dict(result, native_job=data[label]["job"], packets=list(map(sha, raw)))
    return results


def measure(root, through, previous=()):
    """Check all six uninterrupted native and instrumented chains from window 36."""
    paths, decisions = series(root, through, previous)
    before = check(DEFAULT)
    check_ordered(DEFAULT, before)
    parents = {label: row["runs"]["current"]["hashes"]["checkpoint"]
               for label, row in before["frames"].items()}
    jobs = {run["job"] for row in before["frames"].values() for run in row["runs"].values()}
    windows = {}
    for window, data, frames in manifest(through):
        if window == 37:
            jobs.update(row["job"] for frame in frames.values() for row in frame["windows"])
        folder = paths[window]
        windows[str(window)] = measure_window(folder, window, data, frames, parents, jobs)
        if window in decisions:
            require(summary(windows, window) == decisions[window], "changed previous cleaning decision")
    return summary(windows, through)


def summary(windows, through, first=37):
    require(list(windows) == [str(i) for i in range(first, through+1)]
            and all(set(step) == set(LABELS) for step in windows.values()), "noncontiguous coverage")
    rows = [r for step in windows.values() for r in step.values()]
    require(len(rows) == 6*(through-first+1) > 0, "missing window")
    intervals = sum(r["svd"]["intervals"] for r in rows)
    return dict(first=first, through=through, full_period=False, windows=windows,
                intervals=intervals, cell_stage_checks_per_fit=2*512*intervals,
                changed_intervals=sum(r["svd"]["changed_intervals"] for r in rows),
                peak_error={fit: max(r[fit]["maxima"][stage] for r in rows
                                     for stage in ("predictor", "corrector")) for fit in ("svd", "ordered")})


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("through", type=int, choices=[k for k in SERIES if k > 36])
    cli.add_argument("--previous", action="append", type=Path, default=[],
                     help="earlier archive to replay in full, repeat oldest first")
    action = cli.add_mutually_exclusive_group()
    action.add_argument("--check", action="store_true", help="replay the saved two-fit archive")
    action.add_argument("--record", action="store_true", help="create the archive decision once")
    args = cli.parse_args()
    if args.check or args.record:
        result = measure(args.root, args.through, args.previous)
        path = args.root / "verification.json"
        if args.record:
            with path.open("x") as stream:
                json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
                stream.write("\n")
        require(json.loads(path.read_bytes()) == result, "different cleaning replay")
        print(result["intervals"], "intervals,", result["changed_intervals"], "with changed face keys")
        return
    if args.previous:
        cli.error("--previous requires --check or --record")
    for window, data, _ in manifest(args.through):
        folder = args.root / str(window)
        folder.mkdir(parents=True, exist_ok=False)
        (folder / "cases.json").write_text(json.dumps(data, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
