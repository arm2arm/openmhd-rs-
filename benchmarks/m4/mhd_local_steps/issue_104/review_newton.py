#!/usr/bin/env python3
"""Verify Newton's separately frozen t=1/8 dyadic clock qualification."""

import argparse
import json
from pathlib import Path

from campaign import HERE, bits, sha, wave_cases
from reduce import trial_results
from review_short import compare


SOURCE = "e233971d215aa1c574a6bcee31d8cbbb6091c3b7"
REGISTRATION = "bb559b3f03a9e641187ea99b2b572d4f2771d2ec"
PILOT = "travelling-8-rigid"
LEVELS = ("global", "0", "1", "2")


def verify_files(folder, receipt, expected):
    observed = {}
    for row in (folder / receipt).read_text().splitlines():
        digest, name = row.split()
        if name not in expected or sha(folder / name) != digest:
            raise ValueError(f"{folder} has an unexpected digest for {name}")
        observed[name] = digest
    if observed.keys() != expected:
        raise ValueError(f"{folder} has an incomplete {receipt}")
    return observed


def verify_clock(trial, case):
    variant = case["variant"]
    global_ = variant == "global"
    width = 1/65536 if global_ else 1/(2048 << int(variant))
    expected_intervals = int(case["end"]/width)
    events_per_interval = 1 if global_ else 4
    expected_events = expected_intervals * events_per_interval
    diag = trial["diagnostic"]
    observed = [row["time"] for row in diag["events"]]
    reference = [bits(i*width/events_per_interval) for i in range(1, expected_events+1)]
    off_grid = sum(x != y for x, y in zip(observed, reference)) + abs(len(observed)-len(reference))
    half = case["n"]**3//2
    if global_:
        wrong_bins = 0
        step_sizes = all(row["accepted"] == bits(width) for row in diag["events"])
    else:
        wrong_bins = sum(row["bins"] != [half, half, 0, 0] for row in diag["events"])
        step_sizes = trial["events_per_interval"] == {4: expected_intervals}
    checks = dict(grid=not off_grid, populations=not wrong_bins, sizes=step_sizes,
                  no_retries=diag["retries"] == 0,
                  mixed_faces=global_ or trial["mixed_face_posts"] > 0)
    observed_clocks = {k: v for k, v in trial.items() if k in (
        "steps", "finest_cell_steps", "events_per_interval", "mixed_intervals", "mixed_face_posts",
        "abandoned_events")}
    return dict(passed=all(checks.values()), checks=checks, width=width,
                expected_intervals=expected_intervals, observed_intervals=len(trial["interval_ends"]),
                expected_events=expected_events, observed_events=len(observed), off_grid=off_grid,
                wrong_bins=wrong_bins, rejected_trials=diag["retries"], rejected_attempts=diag["rejections"],
                observed_clocks=observed_clocks, expected_bin_population=None if global_ else [half, half, 0, 0],
                observed_populations=None if global_ else diag["bin_populations"])


def review(root, selected):
    source = (root / "source.txt").read_text().strip()
    registration = (root / "registration.txt").read_text().strip()
    if source != SOURCE or registration != REGISTRATION:
        raise ValueError("the Newton solver source or clock registration differs")
    build_status, build_end = (root / "build.finished").read_text().split()
    binary_hash, binary_path = (root / "binary.sha256").read_text().split()
    if build_status != "0" or binary_path != "target/release/examples/m2c-alfven" or len(binary_hash) != 64:
        raise ValueError("the Newton release binary is unverified")
    build = dict(source=source, registration=registration, sha256=binary_hash,
                 job=(root / "build.job").read_text().strip(), finished_utc=build_end,
                 rustc=(root / "rustc.txt").read_text().splitlines())
    committed = json.loads((HERE.parent / "evidence/reana-short-9770fd00.json").read_bytes())
    records, science, missing, families = {}, {}, [], {}
    for case in wave_cases():
        family = case["pair"].removeprefix("wave-")
        if family not in selected:
            continue
        variant, name = case["variant"], case["name"]
        folder = root / "cases" / family / variant
        if not (folder / "finished.txt").is_file():
            missing.append(name)
            continue
        status, finish = (folder / "finished.txt").read_text().split()
        job, node, threads, start = (folder / "started.txt").read_text().splitlines()
        if job != (folder / "job-id.txt").read_text().strip() or threads != "4":
            raise ValueError(f"{folder} job or thread count differs")
        hashes = verify_files(folder, "outputs.sha256",
                              {"evolution.stdout", "evolution.stderr", "catalog.txt", "argv.txt"})
        argv = (folder / "argv.txt").read_text().splitlines()
        if (hashes["catalog.txt"] != committed["records"][name]["case"]["catalog_sha256"]
                or argv != [word.replace("{threads}", "4") for word in case["argv"]]):
            raise ValueError(f"{folder} fixture or selector differs from the original")
        log, stderr = ((folder / f"evolution.{suffix}").read_bytes() for suffix in ("stdout", "stderr"))
        record = dict(job=job, node=node, threads=int(threads), start_utc=start, finish_utc=finish,
                      status=int(status), argv=argv, hashes=hashes)
        if not record["status"]:
            trial = trial_results(case, {}, log, stderr, science)
            record.update(stage=trial["reduced"], clock=verify_clock(trial, case))
            record["passed"] = record["stage"]["passed"] and record["clock"]["passed"]
        else:
            record.update(passed=False, error=stderr.decode())
        records[name] = record

    for family in sorted(selected):
        names = {level: f"wave-{family}-{level}" for level in LEVELS}
        if any(name not in records for name in names.values()):
            continue
        stage_and_clocks = all(records[name]["passed"] for name in names.values())
        if any(name not in science for name in names.values()):
            families[family] = dict(passed=False, stage_and_clocks=stage_and_clocks)
            continue
        reference = names["global"]
        comparison = {level: compare(science[names[level]], science[reference],
                                     records[reference]["stage"]["scales"]) for level in LEVELS[1:]}
        initial, half, quarter = (comparison[level]["magnetic"] for level in LEVELS[1:])
        checks = dict(stage_and_clocks=stage_and_clocks,
                      fields=all(max(norms.values()) <= 0.005 for norms in comparison.values()),
                      magnetic=quarter <= initial or max(initial, quarter) <= 1e-7)
        families[family] = dict(passed=all(checks.values()), checks=checks, norms=comparison,
                                magnetic_initial_over_half=initial/half if half else None,
                                magnetic_half_over_quarter=half/quarter if quarter else None)
    return dict(build=build, records=records, families=families, missing=missing,
                passed=not missing and all(families[f]["passed"] for f in selected))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pilot-only", action="store_true")
    args = parser.parse_args()
    selected = {PILOT} if args.pilot_only else {c["pair"].removeprefix("wave-") for c in wave_cases()}
    result = review(args.archive, selected)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
