"""Evaluate the frozen A gates and summarize optional digit histories."""
import csv
import hashlib
from pathlib import Path
import sys

import numpy as np


def write(name, header, rows):
    with open(name, "w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header.split())
        writer.writerows(rows)


def slope(t, mode):
    use = (t >= 0.50) & (t <= 1.00)
    x = t[use] - t[use].mean()
    return x @ np.log(mode[use]) / (x @ x)


def budget(run):
    q = np.column_stack([run[k] for k in ("mass", "px", "py", "energy")])
    return np.max(np.abs(q - q[0]), axis=0) / q[0, [0, 0, 0, 3]]


def history(name):
    run = np.genfromtxt(Path("results") / name / "history.csv", delimiter=",", names=True)
    if not all(np.isfinite(run[k]).all() for k in run.dtype.names):
        raise ValueError(f"{name} has nonfinite samples")
    if min(run["min_rho"].min(), run["min_p"].min()) <= 0:
        raise ValueError(f"{name} violates positivity")
    return run


def layers(reference):
    if hashlib.sha256(reference.read_bytes()).hexdigest() != (
        "ce9f36369d5f0178b976e12abb0eb99c95fcd37b01f41bbd77379d13d0fcb340"
    ):
        raise ValueError("unexpected reference bytes")
    raw_time, ref, gci = np.loadtxt(reference).T
    t = np.arange(76) / 50
    np.testing.assert_allclose(raw_time, t, rtol=0, atol=1e-10)
    rate = slope(t, ref)
    print("reference slope", rate, "endpoint", ref[-1], "+/-", gci[-1])
    rows = []
    curves = [t]
    errors = []
    ok = True
    for case, limit in zip(("a128", "a256", "a512", "boost"), (0.15, 0.08, 0.04, None)):
        run = history(case)
        np.testing.assert_allclose(run["time"], t, rtol=0, atol=1e-10)
        mode = run["mode"]
        if mode.min() <= 0:
            raise ValueError("nonpositive amplitude")
        growth = slope(t, mode)
        diff = abs(growth / rate - 1)
        error = np.linalg.norm(mode - ref) / np.linalg.norm(ref)
        residual = budget(run)
        if limit is not None:
            ok &= (abs(mode[0] - 0.01) <= 1e-12 and max(residual) <= 1e-10
                   and growth > 0 and diff <= limit)
            errors.append(error)
        else:
            print("boost vs base max absolute M difference", abs(mode - curves[1]).max())
        curves.extend([mode, run["peak_ky"]])
        rows.append([case, int(run["steps"][-1]), growth, diff, mode[-1], error,
                     *residual, run["min_rho"].min(), run["min_p"].min(), run["seconds"][-1]])
    ok &= errors[0] > errors[1] > errors[2] and errors[2] <= 0.05
    write("growth.csv", "case steps slope slope_error M_end curve_error dm dpx dpy dE min_rho min_p seconds", rows)
    write("modes.csv", "t M128 ky128 M256 ky256 M512 ky512 Mboost kyboost", zip(*curves))
    print("adjacent curve orders", -np.diff(np.log2(errors)))
    print("Part A", "PASS" if ok else "FAIL")
    return ok


def digits():
    rows = []
    for case in ("trial2", "trial3", "trial1.6", "b1080", "b2160"):
        run = history(case)
        end, intervals = {"trial2": (0.8, 10), "trial3": (0.6, 10),
                          "trial1.6": (0.7, 10)}.get(case, (0.8, 540))
        np.testing.assert_allclose(run["time"], np.linspace(0, end, intervals+1),
                                   rtol=0, atol=1e-9)
        rows.append([case, int(run["steps"][-1]), *budget(run), run["min_rho"].min(),
                     run["max_rho"].max(), run["min_p"].min(), run["seconds"][-1]])
    write("digits.csv", "case steps dm dpx dpy dE min_rho max_rho min_p seconds", rows)
    comparisons = []
    for i in [0, 135, 270, 405, 540]:
        low, high = [np.fromfile(f"results/b{n}/rho{i:04}.bin", "<f4").astype(float)
                     .reshape(1080, 1920) for n in (1080, 2160)]
        delta = low - high
        comparisons.append([i, i/675, np.abs(delta).mean(), np.sqrt((delta**2).mean()),
                            low.std(), high.std()])
    write("comparison.csv", "frame t L1 L2 std_low std_high", comparisons)


if __name__ == "__main__":
    passed = layers(Path(sys.argv[1]))
    if "--digits" in sys.argv:
        digits()
    sys.exit(0 if passed else 1)
