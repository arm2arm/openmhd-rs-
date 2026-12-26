#!/usr/bin/env python3
"""Replay C2 expansion budgets and compare each 3D field sample to the linear wave."""

import argparse
import cmath
import json
import math
from pathlib import Path


CASES = {
    "homogeneous_expansion": (8, 16, 0.0),
    "alfven_8": (8, 16, 0.1),
    "alfven_16": (16, 32, 0.03),
    "alfven_32": (32, 64, 0.01),
    "alfven_16_half_step": (16, 64, 0.03),
}
START, END, GUIDE, EPS = 0.25, 0.3125, 0.25, 1e-5


def require(ok, message):
    if not ok:
        raise ValueError(message)


def records(path, case):
    lines = path.read_text().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    require(len(runs) == len(ends) == 1 and runs[0] < ends[0]
            and lines[runs[0]] == "running 1 test"
            and lines[ends[0]].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;"),
            f"{case}: require one successful test")
    prefix = f"test {case} ... "
    body = lines[runs[0] + 1:ends[0]]
    require(sum(line.startswith(prefix) for line in body) == 1, f"{case}: wrong test")
    body = [line.removeprefix(prefix) for line in body]
    require(body.count("ok") == 1, f"{case}: missing successful completion")
    for line in body:
        if line.startswith(("EXPAND ", "MODE ")):
            marker, *fields = line.split()
            values = list(map(float, fields))
            require(all(map(math.isfinite, values)), f"{case}: nonfinite record")
            yield marker, values


def relative_difference(left, right, reference):
    errors = math.fsum((x - y) ** 2 for x, y in zip(left, right, strict=True))
    return math.sqrt(errors / math.fsum(y * y for y in reference))


def reference(n):
    # Evaluate the two complex roots of the mode ODE instead of using the
    # sine/cosine amplitudes in the Rust assertion.
    omega = math.tau * GUIDE
    root = -0.25 + 1j * math.sqrt(omega ** 2 - 1 / 16)
    solution = cmath.exp(root * math.log(END / START))
    window = math.sin(math.pi / n) * n / math.pi
    b = EPS * omega / math.sqrt(START) / root.imag * window
    return (b * math.sqrt(END) / omega * (root * solution).imag, b * solution.imag)


def check(directory, case):
    n, steps, limit = CASES[case]
    rows = list(records(directory / f"{case}.txt", case))
    count = n * 16 if limit else 0
    require([tag for tag, _ in rows] == ["EXPAND"] * steps + ["MODE"] * count,
            f"{case}: incomplete or reordered data")
    energy = 0.005 / (5 / 3 - 1) + START * GUIDE ** 2 / 2
    if limit:
        energy += (EPS * n * math.sin(math.pi / n) / math.pi) ** 2 / 4
    peak = [0.] * 5
    for j, (_, data) in enumerate(rows[:steps], 1):
        grid, step, a, tau, cfl, mass, px, py, pz, delta, work, ls, mean, limited = data
        expect = START * (END / START) ** (j / steps)
        require(grid == n and step == j and abs(a - expect) < 1e-14
                and abs(tau - 2 * (1 / math.sqrt(START) - 1 / math.sqrt(a))) < 1e-13
                and 0 < cfl <= 1, f"{case}: clock {j}")
        drift = abs(delta - work) / energy
        require(max(abs(mass - 1), abs(px), abs(py), abs(pz), drift) < 1e-10
                and work > 0, f"{case}: budget {j}")
        if not limit:
            require(abs(work - (a - START) * GUIDE ** 2 / 2) < 1e-13,
                    f"{case}: homogeneous magnetic work {j}")
        require(all(0 <= v < 1e-9 for v in (ls, mean, limited)), f"{case}: divergence {j}")
        peak = list(map(max, peak, [cfl, drift, ls, mean, limited]))

    report = dict(zip(("CFL", "energy_residual", "div_ls", "div_mean", "div_limited"), peak))
    if not limit:
        return report, None
    q, b = reference(n)
    numerical, exact = [[], []], [[], []]
    for i, (_, (index, x, velocity, field)) in enumerate(rows[steps:]):
        require(i == index and x == (i % n + 0.5) / n, f"{case}: changed cell {i}")
        numerical[0].append(velocity)
        numerical[1].append(field)
        exact[0].append(q * math.sin(math.tau * x))
        exact[1].append(b * math.cos(math.tau * x))
    eq, eb = map(relative_difference, numerical, exact, exact)
    require(max(eq, eb) < limit, f"{case}: waveform errors {eq}, {eb}")
    report.update(q_error=eq, field_error=eb, joint=math.hypot(eq, eb))
    return report, (numerical, exact)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    options = parser.parse_args()
    reports, samples = {}, {}
    for case in CASES:
        reports[case], samples[case] = check(options.directory, case)
    joint = [reports[f"alfven_{n}"]["joint"] for n in (8, 16, 32)]
    require(joint[0] >= 2 * joint[1] >= 4 * joint[2], f"joint refinement errors {joint}")
    base, exact = samples["alfven_16"]
    fine, _ = samples["alfven_16_half_step"]
    changes = list(map(relative_difference, base, fine, exact))
    require(max(changes) < 1e-3, f"halved step RMS changes {changes}")
    print(json.dumps(dict(cases=reports, half_step_changes=changes), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
