#!/usr/bin/env python3
"""Replay the limits in PROTOCOL.md from six individual Rust test logs."""

import argparse
import math
from pathlib import Path
import re


COLUMNS = {
    "centred_column": ("0", "0", "false"),
    "displaced_column": ("2", "0", "false"),
    "horizontal_product": ("0", "0", "true"),
    "sheared_product": ("0", "0.25", "true"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def measurements(directory, case, marker, count):
    lines = (directory / f"{case}.txt").read_text().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    require(len(runs) == len(ends) == 1 and runs[0] < ends[0]
            and lines[runs[0]] == "running 1 test"
            and lines[ends[0]].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;"),
            f"{case}: require one successful test")
    # Rust may print the test name before the first measurement or after all of them.
    body = lines[runs[0] + 1:ends[0]]
    prefix = f"test {case} ... "
    require(sum(line.startswith(prefix) for line in body) == 1, f"{case}: wrong test")
    records = [line.removeprefix(prefix) for line in body if line.strip()]
    require(records.count("ok") == 1, f"{case}: missing successful completion")
    rows = [line.split() for line in records if re.match(r"^(JOINT|KICKS)\b", line)]
    require(len(rows) == count and all(row[0] == marker for row in rows),
            f"{case}: wrong measurement count or kind")
    return [row[1:] for row in rows]


def norms(fields, count, case):
    values = list(map(float, fields))
    require(len(values) == count and all(math.isfinite(x) and x >= 0 for x in values),
            f"{case}: invalid error or force residual")
    return values


def report(directory):
    table = ["| Profile | N | Potential | x force | y force | z force | Net force |",
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for case, profile in COLUMNS.items():
        previous = [math.inf] * 4
        product = profile[-1] == "true"
        limits = (0.12, 0.03) if product else (0.01, 0.004)
        rows = measurements(directory, case, "JOINT", 2)
        for n, limit, row in zip((16, 32), limits, rows):
            require(tuple(row[:4]) == (*profile, str(n)), f"{case}: wrong profile or grid")
            *errors, net = norms(row[4:], 5, case)
            require(net < 1e-10, f"{case} {n}: net force")
            for j, value in enumerate(errors):
                if not product and j in (1, 2):
                    require(value < 2e-12, f"{case} {n}: horizontal force")
                else:
                    require(value < min(previous[j], limit), f"{case} {n}: component {j}")
            previous = errors
            values = " | ".join(f"{value:.5g}" for value in [*errors, net])
            table.append(f"| {case.replace('_', ' ')} | {n} | {values} |")

    case = "both_fluids_receive_the_same_acceleration"
    gas, dust = norms(measurements(directory, case, "KICKS", 1)[0], 2, case)
    require(max(gas, dust) < 1e-4, "gas or dust acceleration error")
    measurements(directory, "invalid_deposits_are_rejected_on_every_peer", None, 0)
    print("\n".join(table))
    print(f"\nPeak kick errors were {gas:.5g} for gas and {dust:.5g} for dust.")
    print("Both local peers rejected all five malformed inputs.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory with <test_name>.txt logs")
    report(parser.parse_args().directory)
