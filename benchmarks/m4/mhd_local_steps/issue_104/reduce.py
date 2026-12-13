#!/usr/bin/env python3
"""Verify archived traces and reduce accepted clocks and endpoint controls."""

import argparse
from collections import Counter
import gzip
import hashlib
from io import BytesIO, StringIO
import json
import math
from pathlib import Path
import statistics
import tarfile
from types import SimpleNamespace

from campaign import HERE, bits, local_intervals, real, sha, wave_cases
from review_short import compare, summarize


SOLVERS = ("08a8b196", "9770fd00")


def distribution(widths):
    return dict(count=len(widths), minimum=min(widths), median=statistics.median(widths),
                maximum=max(widths), time_weighted_rms=math.sqrt(
                    math.fsum(dt**3 for dt in widths) / math.fsum(widths)))


def measure_clocks(stdout, local):
    if local:
        intervals, abandoned = local_intervals(stdout)
        grid = [[bits(e["time"]) for e in interval] for interval in intervals]
        mixed = [sum(e["posts"] for e in interval) for interval in intervals]
        ends = [interval[-1]["time"] for interval in intervals]
        finest_ends = [e["time"] for interval in intervals
                       for e in (interval if len(interval) == 1 else interval[1::2])]
        if ends[-1] != 1/8:
            raise ValueError(f"{stdout} did not synchronize at the frozen endpoint")
        return dict(event_grid=grid, interval_ends=list(map(bits, ends)),
                    steps=distribution([b-a for a, b in zip([0., *ends], ends)]),
                    finest_cell_steps=distribution([b-a for a, b in zip(
                        [0., *finest_ends], finest_ends)]),
                    events_per_interval=dict(Counter(map(len, intervals))),
                    mixed_intervals=sum(posts > 0 for posts in mixed),
                    mixed_face_posts=sum(mixed), abandoned_trials=abandoned,
                    minimum_observed_retries=len(abandoned),
                    abandoned_events=sum(map(len, abandoned)),
                    archived_retry_count=None,
                    first_interval_mixed_face_posts=mixed[0])
    ends = {}
    with stdout.open("rb") as stream:
        for line in stream:
            if line.startswith(b"GLOBAL_WAVE_EVENT "):
                _, step, time, *_ = line.split()
                if ends.setdefault(int(step), time.decode()) != time.decode():
                    raise ValueError(f"{stdout} has inconsistent global stage times")
    values = [real(b.encode()) for b in ends.values()]
    if values[-1] != 1/8 or list(ends) != list(range(1, len(ends)+1)):
        raise ValueError(f"{stdout} has an incomplete global clock")
    widths = [b-a for a, b in zip([0., *values], values)]
    return dict(interval_ends=list(ends.values()),
                steps=distribution(widths))


def diagnostics(stdout, stderr, local):
    retry_counts = Counter()
    populations = Counter()
    accepted_bins = []
    events = []
    accepted_widths = []
    with stdout.open("rb") as stream:
        for line in stream:
            words = line.split()
            if words[0] == b"MHD104_LOCAL_EVENT":
                retry_counts[int(words[1])] += 1
                events.append(dict(retries=int(words[1]), bins=list(map(int, words[2:6])),
                                   time=words[6].decode()))
            elif words[0] == b"LOCAL_WAVE_EVENT" and words[2] == words[3]:
                bins = tuple(events[-1]["bins"])
                populations[bins] += 1
                accepted_bins.append(bins)
            elif words[0] == b"MHD104_GLOBAL_EVENT":
                retry_counts[int(words[1])] += 1
                events.append(dict(retries=int(words[1]), start=words[2].decode(),
                                   time=words[3].decode(), cfl=words[4].decode(),
                                   proposal=words[5].decode(), accepted=words[6].decode()))
                accepted_widths.append(real(words[6]))
    proposals, rejections = [], []
    with stderr.open() as stream:
        for line in stream:
            words = line.strip().split(maxsplit=6)
            if not words:
                continue
            if words[0] == "MHD104_PROPOSE":
                start, width, low, high, cap = words[1:6]
                low_value, high_value = real(low.encode()), real(high.encode())
                cfl = min(low_value + 0.5*(high_value-low_value), 8*low_value)
                state = dict(start=start, width=width, cfl_min=low, cfl_max=high, cap=cap)
                state["bins"] = json.loads(words[6][5:-1]) if words[6].startswith("Some(") else None
                state["unhalved_limits"] = [limit for limit, value in (
                    ("CFL", cfl), ("cap", real(cap.encode())), ("remaining", 1/8-real(start.encode()))
                ) if value == min(cfl, real(cap.encode()), 1/8-real(start.encode()))]
                proposals.append(state)
            elif words[0] == "MHD104_REJECT":
                rejections.append(dict(start=words[1], width=words[2], partial_tick=int(words[3]),
                                       reason=" ".join(words[4:])))
            elif words[0] == "MHD104_GLOBAL_REJECT":
                rejections.append(dict(start=words[1], width=words[2], reason=" ".join(words[3:])))
    retries = sum(k*v for k, v in retry_counts.items())
    if retries != len(rejections):
        raise ValueError(f"{stdout} disagrees with the rejection log")
    if local:
        groups, _ = local_intervals(stdout)
        start = 0.
        cell_widths = [Counter() for _ in range(4)]
        for active, bins in zip(groups, accepted_bins, strict=True):
            end = active[-1]["time"]
            for bin_, owners in enumerate(bins):
                if owners:
                    repeats = (1 << bin_) if len(active) > 1 else 1
                    # The single-bin path reports original bins but advances once
                    # by the selected bin's duration in synchronized Heun.
                    cell_widths[bin_][bits((end-start)/repeats)] += repeats*owners
            start = end
        limits = Counter("+".join(p["unhalved_limits"]) for i, p in enumerate(proposals)
                         if not i or p["start"] != proposals[i-1]["start"])
        return dict(retries=retries, retry_events=retry_counts, proposals=proposals,
                    rejections=rejections, events=events, initial_limit_counts=limits,
                    bin_populations=[dict(bins=bins, intervals=count)
                                     for bins, count in sorted(populations.items())],
                    cell_step_histograms=cell_widths)
    result = dict(retries=retries, retry_events=retry_counts, events=events, rejections=rejections,
                  accepted_widths=distribution(accepted_widths))
    for event in events:
        start, cfl, proposed = (real(event[k].encode()) for k in ("start", "cfl", "proposal"))
        event["cfl_is_binding"] = proposed == cfl
        event["endpoint_is_binding"] = proposed == 1/8-start
        event["original_cap_is_binding"] = proposed == 1/512
    return result


def archived(root, cases):
    records = {}
    for source in SOLVERS:
        summary = json.loads((HERE.parent / "evidence" / f"reana-short-{source}.json").read_bytes())
        archive_root = root / f"reana-cases-{source}"
        records[source] = dict(cases={}, comparisons={
            name: comp for name, comp in summary["comparisons"].items() if name.startswith("wave-")
        })
        for case in cases:
            name = case["name"]
            folder = archive_root / name / "outputs"
            committed = summary["records"][name]
            record = json.loads((folder / "case-results.json").read_bytes())
            if any(record[k] != committed[k] for k in ("case", "runs")):
                raise ValueError(f"{folder} differs from the committed receipt")
            with tarfile.open(folder / "traces.tar.gz") as archive:
                raw = archive.extractfile("evolution.stdout").read()
            digest = hashlib.sha256(raw).hexdigest()
            if digest != record["runs"]["evolution"]["stdout"]:
                raise ValueError(f"{folder} stdout differs from the committed digest")
            # A fresh BytesIO per scan avoids extracting scientific states to disk.
            trace = SimpleNamespace(open=lambda _: BytesIO(raw))
            clocks = measure_clocks(trace, case["variant"] != "global")
            if case["variant"] == "global":
                # The cap is an upper bound on the proposal. If every
                # accepted step equals it, no accepted step was halved.
                widths = clocks["steps"]
                clocks["archived_retry_count"] = (
                    0 if widths["minimum"] == widths["maximum"] == 1/512 else None
                )
            records[source]["cases"][name] = dict(
                stdout=digest, binary=record["case"]["binary"], source=record["case"]["source"],
                catalog_sha256=record["case"]["catalog_sha256"],
                scientific_sha256=committed["reduced"]["scientific_sha256"], **clocks)
    return records


def alignment(local, original, fine):
    dots, aa, bb = [], [], []
    for key, row in fine.items():
        volume, field = row[0], row[4]
        a = [x-y for x, y in zip(local[key][4], field)]
        b = [x-y for x, y in zip(original[key][4], field)]
        dots.append(volume*math.fsum(x*y for x, y in zip(a, b)))
        aa.append(volume*math.fsum(x*x for x in a))
        bb.append(volume*math.fsum(x*x for x in b))
    return math.fsum(dots) / math.sqrt(math.fsum(aa)*math.fsum(bb))


def comparison_results(records, science, cases):
    comparisons = {}
    for case in cases.values():
        if case["variant"] != "global":
            continue
        wave = case["pair"]
        family = wave.removeprefix("wave-")
        global_ = case["name"]
        if global_ not in science:
            continue
        scales = records[global_]["reduced"]["scales"]

        def diff(a, b):
            return compare(science[a], science[b], scales)

        fine = f"fine-{family}-8192"
        alternative = f"fine-{family}-4096"
        half = set(records[global_]["low_x_owners"])

        def magnetic_halves(name, reference):
            reference_rows = science[reference]
            scale = math.fsum(row[0] for row in reference_rows.values()) * scales[3]
            contributions = {True: [], False: []}
            for key, row in reference_rows.items():
                contributions[key.decode() in half].append(
                    row[0]*math.dist(row[4], science[name][key][4])/scale)
            return [math.fsum(contributions[side]) for side in (True, False)]

        for name in sorted(science):
            if name == global_ or family not in name:
                continue
            comparison = dict(original=diff(name, global_))
            if fine in science:
                comparison["fine_8192"] = diff(name, fine)
                comparison["fine_8192_magnetic_halves"] = magnetic_halves(name, fine)
                comparison["error_cosine"] = (
                    alignment(science[name], science[global_], science[fine])
                    if name != fine and comparison["fine_8192"]["magnetic"] else None
                )
            if alternative in science:
                comparison["fine_4096"] = diff(name, alternative)
            comparisons.setdefault(family, {})[name] = comparison
        if fine in science:
            comparisons[family][global_] = dict(fine_8192=diff(global_, fine))
        for denom in (2048, 4096):
            mixed, uniform = (f"{mode}-{family}-{denom}" for mode in ("mixed", "uniform"))
            if mixed in science and uniform in science:
                comparisons[family][mixed]["uniform_midpoint"] = diff(mixed, uniform)
        for level in ("0", "2"):
            macro = f"macro-{family}-{level}"
            if macro in science and f"{wave}-{level}" in science:
                comparisons[family][macro]["independent_clock"] = diff(macro, f"{wave}-{level}")
            for subdivision in (1, 2):
                replay = f"replay-{family}-{level}-{subdivision}"
                if replay in science and f"{wave}-{level}" in science:
                    comparisons[family][f"{wave}-{level}"][f"replay_{subdivision}"] = diff(
                        f"{wave}-{level}", replay)
        for subdivision in (1, 2):
            first, quarter = (f"replay-{family}-{level}-{subdivision}" for level in ("0", "2"))
            if first in science and quarter in science:
                comparisons[family][quarter]["matched_coarse"] = diff(quarter, first)
        if all(f"macro-{family}-{level}" in science for level in ("0", "2")):
            comparisons[family][f"macro-{family}-2"]["matched_coarse"] = diff(
                f"macro-{family}-2", f"macro-{family}-0")
    return comparisons


def trial_results(case, record, log, stderr, science):
    class Trace:
        def __init__(self, data):
            self.data = data

        def open(self, mode):
            return BytesIO(self.data)

    name = case["name"]
    local = case["variant"] != "global"
    stdout = Trace(log)
    with stdout.open("rb") as stream:
        reduced, science[name] = summarize(case, SimpleNamespace(extractfile=lambda _: stream))
    owners = [row[1].decode() for row in (line.split() for line in log.splitlines()
                                         if line.startswith(b"CELL ")) if real(row[5]) < 0.5]
    clock = measure_clocks(stdout, local)
    diagnostic = diagnostics(stdout, SimpleNamespace(open=lambda: StringIO(stderr.decode())), local)
    if local:
        completed, _ = local_intervals(stdout)
        diagnostic["bins_by_accepted_interval"] = [
            diagnostic["events"][interval[-1]["step"]-1]["bins"] for interval in completed
        ]
    return dict(record, reduced=reduced, low_x_owners=owners, **clock, diagnostic=diagnostic)


def mac(runs, cases):
    records, science, stopped = {}, {}, {}
    provenance = json.loads((runs / "build.json").read_bytes())
    for folder in sorted(runs.iterdir()):
        if not folder.is_dir():
            continue
        name = folder.name
        receipt = folder / "execution.json"
        if not receipt.exists():
            stopped[name] = "no terminal receipt"
            continue
        record = json.loads(receipt.read_bytes())
        log = folder / "evolution.stdout"
        stderr = folder / "evolution.stderr"
        for path, key in ((log, "stdout"), (stderr, "stderr"), (folder / "catalog.txt", "catalog_sha256")):
            if sha(path) != record[key]:
                raise ValueError(f"{path} differs from execution receipt")
        if record["status"]:
            records[name] = record
            continue
        case = cases.get(name)
        if case is None:
            mode, wave, n, motion, *_ = name.split("-")
            variant = "global" if mode in ("fine", "replay") else "0"
            case = cases[f"wave-{wave}-{n}-{motion}-{variant}"]
        records[name] = trial_results(dict(case, name=name), record, log.read_bytes(),
                                      stderr.read_bytes(), science)
    return dict(provenance=provenance, records=records, stopped=stopped,
                comparisons=comparison_results(records, science, cases))


def reana(runs, cases):
    records, science, missing, experiments = {}, {}, [], []
    for directory in runs:
        plan = json.loads((directory / "experiment.json").read_bytes())
        experiments.append(plan)
        for package in plan["packages"]:
            folder = directory / package["directory"]
            if sha(folder / "case.json") != package["inputs"]["case.json"]:
                raise ValueError(f"{folder} has a modified case manifest")
            case = json.loads((folder / "case.json").read_bytes())
            if case["source"] != plan["source"] or sha(folder / "catalog.txt") != case["catalog_sha256"]:
                raise ValueError(f"{folder} differs from the original catalog or pinned build")
            if "diagnostic_clock_sha256" in case and sha(folder / "clock.txt") != case["diagnostic_clock_sha256"]:
                raise ValueError(f"{folder} has a modified prescribed clock")
            outputs = folder / "outputs"
            if not (outputs / "traces.tar.gz").exists():
                missing.append(case["name"])
                continue
            record = json.loads((outputs / "case-results.json").read_bytes())
            if record["case"] != case:
                raise ValueError(f"{folder} executed a different case")
            with tarfile.open(outputs / "traces.tar.gz") as archive:
                log = archive.extractfile("evolution.stdout").read()
                stderr = archive.extractfile("evolution.stderr").read()
            checked = record["runs"]["evolution"]
            if (hashlib.sha256(log).hexdigest() != checked["stdout"]
                    or hashlib.sha256(stderr).hexdigest() != checked["stderr"]):
                raise ValueError(f"{folder} differs from the execution receipt")
            record["submission"] = json.loads((folder / "submission.json").read_bytes())
            records[case["name"]] = (
                trial_results(case, record, log, stderr, science) if record["passed"]
                else dict(record, failure=stderr.decode())
            )
            if record["passed"] and "diagnostic_clock_sha256" in case:
                targets = (folder / "clock.txt").read_text().splitlines()
                if records[case["name"]]["interval_ends"] != targets:
                    raise ValueError(f"{folder} left the prescribed clock")
    return dict(experiments=experiments, records=records, missing=missing,
                comparisons=comparison_results(records, science, cases))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--mac", type=Path)
    parser.add_argument("--reana", type=Path, action="append")
    args = parser.parse_args()
    cases = {case["name"]: case for case in wave_cases()}
    result = {"archived": archived(args.archive, cases.values())}
    if args.mac:
        result["mac"] = mac(args.mac, cases)
    if args.reana:
        result["reana"] = reana(args.reana, cases)
    original = result["archived"]["9770fd00"]["cases"]
    for flavor in ("mac", "reana"):
        if flavor in result:
            for name, record in result[flavor]["records"].items():
                if name in original and "reduced" in record:
                    old = original[name]
                    record["matches_archived"] = dict(
                        scientific=record["reduced"]["scientific_sha256"] == old["scientific_sha256"],
                        synchronization_times=record["interval_ends"] == old["interval_ends"],
                        event_times=record.get("event_grid") == old.get("event_grid"),
                        accepted_mixed_face_posts=record.get("mixed_face_posts") == old.get("mixed_face_posts"))
    data = (json.dumps(result, indent=2, allow_nan=False) + "\n").encode()
    if args.output.suffix == ".gz":
        args.output.write_bytes(gzip.compress(data, mtime=0))
    else:
        args.output.write_bytes(data)


if __name__ == "__main__":
    main()
