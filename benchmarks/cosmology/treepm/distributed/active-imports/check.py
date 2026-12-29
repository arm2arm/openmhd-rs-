#!/usr/bin/env python3
"""Replay the clock and particle communication checks from three test logs."""

import argparse
import hashlib
import json
from pathlib import Path
import re


def require(ok, message):
    if not ok:
        raise ValueError(message)


def records(directory, suffix):
    case = "active_imports_" + suffix
    raw = (directory / (case + ".txt")).read_bytes()
    provenance = directory / "provenance.json"
    if provenance.exists():
        run = json.loads(provenance.read_text())["runs"][case]
        require(run["archived_sha256"] == hashlib.sha256(raw).hexdigest(),
                f"{case}: archived stdout digest")
        require(run["return_code"] == 0 and run["args"][1:] == [case, "--exact", "--nocapture"],
                f"{case}: invocation or exit status")
    lines = raw.decode().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    require(len(runs) == len(ends) == 1 and runs[0] < ends[0]
            and lines[runs[0]] == "running 1 test"
            and lines[ends[0]].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;"),
            f"{case}: expected one passing test")
    prefix = f"test {case} ... "
    body = lines[runs[0] + 1:ends[0]]
    require(sum(line.startswith(prefix) for line in body) == 1, f"{case}: test name")
    lines = [line.removeprefix(prefix) for line in body if line.strip()]
    require(lines.count("ok") == 1, f"{case}: missing successful completion")
    return [line for line in lines if line != "ok"]


def report(text, total):
    text = text.removeprefix("Some(").removesuffix(")")
    match = re.fullmatch(
        r"BlockStepReport \{ particles_per_bin: \[([0-9, ]+)\], "
        r"pair_kicks_per_bin: \[([0-9, ]+)\], finest_intervals: ([0-9]+), mesh_evaluations: 1 \}",
        text)
    require(match, f"invalid bin report {text}")
    bins, pairs = (tuple(map(int, row.split(", "))) for row in match.groups()[:2])
    require(len(pairs) == len(bins) and sum(bins) == total and bins[-1] > 0
            and 1 << (len(bins) - 1) == int(match[3]), "inconsistent bin report")
    return bins, pairs


def check(directory):
    mixed = records(directory, "mixed_clocks")
    require(len(mixed) == 10, "missing or extra mixed-clock records")
    print("| Ranks | Step | Interior full | Interior active | Saved | Endpoint full | Endpoint active |")
    print("| ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    serial = {}
    for j, line in enumerate(mixed[:9]):
        marker, ranks, step, full, active, end_full, end_active, bins = line.split(maxsplit=7)
        rank = (1, 3, 8)[j // 3]
        require((marker, ranks, step) == ("IMPORTS", str(rank), str(j % 3)), "mixed layout")
        full, active, end_full, end_active = map(int, (full, active, end_full, end_active))
        require(min(full, active, end_full, end_active) >= 0, "negative particle count")
        if rank == 1:
            require(full == active == end_full == end_active == 0, "one-rank exchange")
        if step == "1":
            require(bins == "None" and full == active == 0, "shared step")
        else:
            clocks = report(bins, 600)
            require(sum(n > 0 for n in clocks[0]) >= 2, "mixed clocks required")
            require(clocks == serial.setdefault(step, clocks), "rank-dependent clocks")
            require(rank == 1 or active < full, "no reduction of interior particle rows")
        fraction = f"{1 - active / full:.2%}" if full else "—"
        print(f"| {rank} | {step} | {full} | {active} | {fraction} | {end_full} | {end_active} |")

    marker, full, active, bins = mixed[-1].split(maxsplit=3)
    require(marker == "DEEP" and report(bins, 64)[0] == (0,) * 7 + (32, 32), "deep clocks")
    total = 255 * 64 * 3
    require(int(full) == total and int(active) == total - 128 * 32, "directed slow transfers")
    print(f"\nThe four-rank rectangle received {full} and {active} interior rows.")

    restore = records(directory, "restore_across_layouts")
    require(len(restore) == 2, "restore count")
    clocks = []
    for line in restore:
        marker, n, m, before, after, bins = line.split(maxsplit=5)
        require((marker, n, m) == ("RESTORE", "2", "4")
                and min(int(before), int(after)) >= 0, "restart layout")
        clocks.append(report(bins, 600))
    require(clocks[0] == clocks[1], "restart clocks")
    print("Both 2 to 4 rank restores passed.")

    single = records(directory, "collective_and_single_clock")
    require(len(single) == 2, "single clock record count")
    marker, full, active, bins = single[0].split(maxsplit=3)
    require(marker == "SINGLE" and int(full) == int(active) > 0
            and report(bins, 64)[0] == (0, 0, 64), "single clock")
    require(single[1] == "COLLECTIVE 4 3 rejected intact retried", "disagreement control")
    print(f"The one-clock runs each received {full} interior rows. The collective retry passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with <test_name>.txt logs")
    check(parser.parse_args().directory)
