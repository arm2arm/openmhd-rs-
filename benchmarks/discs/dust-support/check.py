#!/usr/bin/env python3
"""Replay PROTOCOL.md from four individual <test_name>.txt Rust logs.

Run python3 -B benchmarks/discs/dust-support/check.py DIRECTORY. The logs
report endpoint errors and mass budgets. Sign, cell positivity, finiteness
and step progress are assertions inside the named Rust tests.
"""

import argparse
import math
from pathlib import Path


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def measurements(directory, case):
    lines = (directory / f"{case}.txt").read_text().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    require(
        len(runs) == len(ends) == 1
        and runs[0] < ends[0]
        and lines[runs[0]] == "running 1 test"
        and lines[ends[0]].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;"),
        f"{case}: require one successful test",
    )
    body = lines[runs[0] + 1 : ends[0]]
    # The Rust harness can print the test name before or after the data.
    prefix = f"test {case} ... "
    require(sum(line.startswith(prefix) for line in body) == 1, f"{case}: wrong test")
    rows = [line.removeprefix(prefix).strip() for line in body if line.strip()]
    require(rows and rows[-1] == "ok", f"{case}: missing successful completion")
    return [line.split() for line in rows[:-1]]


def values(row, prefix, count):
    require(row[: len(prefix)] == prefix, f"expected {prefix}, found {row}")
    fields = [float(field) for field in row[len(prefix) :]]
    require(
        len(fields) == count and all(math.isfinite(x) and x >= 0 for x in fields),
        f"invalid values in {row}",
    )
    return fields


def advance(row, duration):
    steps, largest, gas, dust = values(row, ["ADVANCE"], 4)
    require(steps.is_integer() and steps >= 1, f"invalid step count in {row}")
    require(
        duration * (1 - 1e-12) <= steps * largest and 0 < largest <= duration,
        f"inconsistent step length in {row}",
    )
    require(max(gas, dust) < 1e-10, f"mass conservation in {row}")
    return largest, gas, dust


def report(directory):
    budgets = []
    output = [
        "| Vertical levels | Drift error | Height ratio | Terminal prediction |",
        "| ---: | ---: | ---: | ---: |",
    ]
    rows = measurements(directory, "terminal_drift")
    require(len(rows) == 4, "incomplete terminal drift ladder")
    for j, (n, limit, shrink_limit) in enumerate([(24, 0.12, 0.002), (48, 0.06, 0.001)]):
        budgets.append(advance(rows[2 * j], 0.25))
        rms, ratio, target, largest = values(rows[2 * j + 1], ["TERMINAL", str(n)], 4)
        require(largest == budgets[-1][0], f"inconsistent step at N={n}")
        require(abs(target - math.exp(-0.0025)) < 1e-12, "wrong terminal prediction")
        require(rms < limit, f"drift error at N={n}")
        require(0 < ratio < 1 and abs(ratio - target) < shrink_limit, f"height at N={n}")
        output.append(f"| {n} | {rms:.5g} | {ratio:.7g} | {target:.7g} |")

    output.extend([
        "",
        "| Drag | Levels | Gas error | Dust error | Height with D | Height without D |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ])
    for law in ["Constant", "Epstein"]:
        rows = measurements(directory, f"{law.lower()}_support")
        require(len(rows) == 6, f"incomplete {law} support ladder")
        for j, (n, limit) in enumerate([(24, 0.025), (48, 0.0125)]):
            budgets.extend(advance(rows[3 * j + k], 0.5) for k in range(2))
            gas, dust, held, free = values(rows[3 * j + 2], ["SUPPORT", law, str(n)], 4)
            require(max(gas, dust, abs(held - 1)) < limit, f"{law} profile at N={n}")
            require(0 < free < 1 and held - free > 0.003, f"{law} contraction at N={n}")
            output.append(
                f"| {law} | {n} | {gas:.5g} | {dust:.5g} | {held:.7g} | {free:.7g} |"
            )

    rows = measurements(directory, "ratio_diffusion")
    require(len(rows) == 4, "incomplete ratio controls")
    output.append("")
    for j, slope in enumerate(["0", "0.1"]):
        budgets.append(advance(rows[2 * j], 0.001))
        require(rows[2 * j][1] == "1", "ratio control needs exactly one step")
        (error,) = values(rows[2 * j + 1], ["RATIO", slope], 1)
        require(error < 1e-11, f"diffusion error at slope {slope}")
        output.append(f"Peak density error for slope {slope} was {error:.5g}.")
    gas = max(row[1] for row in budgets)
    dust = max(row[2] for row in budgets)
    output.append(f"Peak fractional mass errors were {gas:.5g} for gas and {dust:.5g} for dust.")
    print("\n".join(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    report(parser.parse_args().directory)
