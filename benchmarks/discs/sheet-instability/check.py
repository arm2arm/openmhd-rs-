#!/usr/bin/env python3
"""Check one frozen set of shearing-sheet histories, without a mesh solver."""
import argparse
import cmath
from functools import lru_cache
import math
from pathlib import Path
import re


TOOMRE = {"grow625": 0.625, "grow800": 0.8, "wave1250": 1.25, "wave2000": 2.0}
SWING = ("swing", "magnetic")
GRIDS = (16, 32, 64)
COEFFICIENTS = "dc ds uc us vc vs pc ps bxc bxs byc bys".split()
BUDGET = "mass px py pz energy".split()
COLUMNS = (["t", "steps"] + COEFFICIENTS + ["residual", "rho_min", "p_min"] + BUDGET
           + ["gravity_balance", "net_gravity", "mean_error", "centred", "face"])


def require(condition, message):
    if not condition:
        raise ValueError(message)


def cases(axis):
    for name in (TOOMRE if axis else SWING):
        for n in GRIDS:
            yield name, n, "standard"
    if axis:
        yield "grow800", 32, "half"
        yield "grow800", 32, "boost"
    else:
        yield "magnetic", 32, "restart"


def duration(name):
    if name in SWING:
        return 3
    return 2 if TOOMRE[name] < 1 else 10


def theory(name):
    """Absolute angular frequency on the stable branch, growth otherwise."""
    return math.sqrt(abs(2 - 2 / TOOMRE[name]))


def axisymmetric(name, time):
    w = theory(name)
    if TOOMRE[name] < 1:
        c, s = math.exp(w * time), 0.
        uc, us = 0., -w * c
    else:
        c, s = math.cos(w * time), math.sin(w * time)
        uc, us = w * c, w * s
    return c, s, uc, us, -s/2, c/2, c, s, 0., 0., 0., 0.


def rhs(time, state, magnetic):
    """Linearised Euler or ideal MHD in physical Fourier components."""
    d, u, v, bx, by = state
    k = -2 + 1.5 * time
    x = 0.15 if magnetic else 0.
    y = (0.3 - 1.5 * time * x) if magnetic else 0.
    enthalpy = (1 - 2 / (1.1358 * math.hypot(k, 1))) * d
    current = k * by - bx
    induction = y * u - x * v
    return (-k*u - v, 2*v + k*enthalpy + y*current,
            -0.5*u + enthalpy - x*current, induction, -k*induction - 1.5*bx)


def integrate(magnetic, subdivisions):
    """Classical RK4 at fixed steps 1/subdivisions, sampled every 1/4."""
    h = 1 / subdivisions
    state = (1., 0.5, -0.25, 0., 0.)
    yield state
    for step in range(3 * subdivisions):
        t = step * h

        def shift(slope, delta):
            return tuple(value + delta * rate for value, rate in zip(state, slope))

        a = rhs(t, state, magnetic)
        b = rhs(t + h/2, shift(a, h/2), magnetic)
        c = rhs(t + h/2, shift(b, h/2), magnetic)
        d = rhs(t + h, shift(c, h), magnetic)
        state = shift((i + 2*j + 2*k + l for i, j, k, l in zip(a, b, c, d)), h/6)
        if (step + 1) % (subdivisions // 4) == 0:
            yield state


@lru_cache(maxsize=None)
def reference(name):
    if name in TOOMRE:
        return tuple(axisymmetric(name, i/4) for i in range(4 * duration(name) + 1))
    require(name in SWING, "unknown leading wave")
    magnetic = name == "magnetic"
    coarse = list(integrate(magnetic, 512))
    fine = list(integrate(magnetic, 1024))
    require(len(coarse) == len(fine) == 13, "incomplete leading-wave integration")
    rows = []
    for i, (a, b) in enumerate(zip(coarse, fine)):
        require(all(abs(x-y) < 1e-9 for x, y in zip(a, b)), "reference step error")
        d, u, v, bx, by = b
        require(abs((-2 + 1.5 * i/4) * bx + by) < 1e-9, "reference divergence")
        rows.append((d, 0., 0., u, 0., v, d, 0., bx, 0., by, 0.))
    return tuple(rows)


def amplitudes(row):
    return tuple(row[k] for k in COEFFICIENTS)


def read(path, name, n, variant):
    lines = path.read_text().splitlines()
    count = 4 * duration(name) + 1
    require(len(lines) == count + 3, f"{path}: wrong record count")
    require(lines[:2] == [f"RUN {name} {n} {variant}", "COLUMNS " + " ".join(COLUMNS)],
            f"{path}: wrong run or columns")
    require(re.fullmatch("COMPLETE [0-9a-f]{64}", lines[-1]), f"{path}: missing digest")
    rows = []
    for i, line in enumerate(lines[2:-1]):
        info = f"{path}, sample {i}"
        words = line.split()
        require(len(words) == len(COLUMNS) + 1 and words[0] == "ROW", f"{info}: row format")
        row = dict(zip(COLUMNS, map(float, words[1:])))
        require(all(map(math.isfinite, row.values())), f"{info}: nonfinite")
        stride = 2*n if variant == "half" else n
        require(row["t"] == i/4 and int(words[2]) == i*stride, f"{info}: wrong time or step")
        require(all(row[k] >= 0 for k in
                    ("residual", "net_gravity", "mean_error", "centred", "face")),
                f"{info}: negative norm")
        rows.append(row)
    require(all(abs(a-b) < 1e-8 for a, b in zip(amplitudes(rows[0]), reference(name)[0])),
            f"{path}: inconsistent initial state")
    return rows, lines[-1].split()[1]


def limits(rows):
    return all(r["rho_min"] > 0 and r["p_min"] > 0
               and max(abs(r[k]) for k in BUDGET) < 1e-9
               and r["net_gravity"] < 1e-9 and abs(r["gravity_balance"]) < 1e-8
               and max(r["mean_error"], r["centred"]) < 1e-10
               for r in rows)


def rate(rows, growing):
    coefficients = [complex(r["dc"], r["ds"]) for r in rows]
    require(all(abs(z) > 0 for z in coefficients), "vanishing density coefficient")
    elapsed = rows[-1]["t"] - rows[0]["t"]
    if growing:
        return (math.log(abs(coefficients[-1])) - math.log(abs(coefficients[0]))) / elapsed
    turns = [cmath.phase(b/a) for a, b in zip(coefficients, coefficients[1:])]
    require(all(abs(turn) < math.pi/2 for turn in turns), "unresolved wave phase")
    return math.fsum(turns) / elapsed


def errors(name, rows):
    expected = reference(name)
    require(len(rows) == len(expected), "wrong trajectory length")
    norm = math.hypot(*(v for row in expected for v in row))
    error = math.hypot(*(math.dist(amplitudes(r), ref) for r, ref in zip(rows, expected)))
    outside = math.hypot(*(r["residual"] for r in rows))
    return error / norm, outside / norm


def convergence(errors):
    a, b, c = errors
    order = math.log2(a/c)/2 if a > 0 and c > 0 else None
    return order, a > b > c > 0 and order >= 1.5 and c < 0.05


def compare(folder, axis):
    results, rates = {}, {}
    passed = True
    print("| Case | N | Variant | Measured rate | Theory | Mode error | Outside mode | "
          "Max budget | Max gravity residual | Max h face divergence | Budgets and extrema |")
    print("| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for key in cases(axis):
        name, n, variant = key
        path = folder / f"{name}-{n}-{variant}.txt"
        rows, digest = read(path, *key)
        error, residual = errors(name, rows)
        results[key] = (rows, digest, error, residual)
        ok = limits(rows)
        passed &= ok
        if axis:
            rates[key] = rate(rows, TOOMRE[name] < 1)
            measured, analytic = f"{rates[key]:.7f}", f"{theory(name):.7f}"
        else:
            measured, analytic = "—", "—"
        budget = max(abs(row[k]) for row in rows for k in BUDGET)
        work = max(abs(row["gravity_balance"]) for row in rows)
        face = max(row["face"] for row in rows)
        print(f"| {name} | {n} | {variant} | {measured} | {analytic} | {error:.5g} | "
              f"{residual:.5g} | {budget:.3g} | {work:.3g} | {face:.3g} | {'pass' if ok else 'fail'} |")
    print()
    for name in (TOOMRE if axis else SWING):
        fine = name, 64, "standard"
        order, ok = convergence([results[name, n, "standard"][2] for n in GRIDS])
        ok &= results[fine][3] < 0.05
        detail = ""
        if axis:
            bias = abs(rates[fine] / theory(name) - 1)
            ok &= bias < 0.01
            detail = f", relative rate error {bias:.5g}"
        value = "undefined" if order is None else f"{order:.3f}"
        print(f"- {name}, order {value}{detail}, {'pass' if ok else 'fail'}.")
        passed &= ok
    if axis:
        base = rates["grow800", 32, "standard"]
        for variant, limit in (("half", 0.002), ("boost", 1e-8)):
            diff = abs(rates["grow800", 32, variant] - base)
            print(f"- {variant}, rate change {diff:.4g}, {'pass' if diff < limit else 'fail'}.")
            passed &= diff < limit
    else:
        identical = results["magnetic", 32, "restart"][:2] == results["magnetic", 32, "standard"][:2]
        print("- Magnetic restart", "pass." if identical else "fail.")
        passed &= identical
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("list-axis", "list-swing", "axis", "all"))
    parser.add_argument("rows", type=Path, nargs="?")
    args = parser.parse_args()
    if args.phase.startswith("list-"):
        for key in cases(args.phase == "list-axis"):
            print(*key)
        return
    if args.rows is None:
        parser.error("please give the history directory")
    passed = compare(args.rows, True)
    if args.phase == "all" and passed:
        print()
        passed = compare(args.rows, False)
    if not passed:
        raise SystemExit("Failed the registered sheet comparison")


if __name__ == "__main__":
    main()
