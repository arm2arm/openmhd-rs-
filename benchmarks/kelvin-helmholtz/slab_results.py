"""Audit the two moving ladders. Rows cut short retain a failed verdict."""
from pathlib import Path
import sys
import subprocess

import numpy as np

from analyse import history, layers, slope, write


def inspect(case, r):
    q = np.column_stack([r[k] for k in ("mass", "px", "py", "pz", "energy")])
    drift = np.abs(q-q[0])/q[0, [0, 0, 0, 0, 4]]
    bad = ((r["vz"] > 1e-8) | (r["dz"] > 1e-8) | (r["vol_err"] > 1e-10)
           | (r["added"] != 0) | (drift.max(axis=1) > 1e-10))
    first = r["time"][bad][0] if bad.any() else ""
    return [case, r["time"][-1], int(r["steps"][-1]), *drift.max(axis=0),
            r["vol_err"].max(), r["vz"].max(), r["dz"].max(), r["min_rho"].min(),
            r["min_p"].min(), r["added"].max(), r["seconds"][-1], first]


HEADER = "case end steps dm dpx dpy dpz dE volume_error vz dz min_rho min_p added seconds first_bad"


def ladder(reference):
    if not layers(reference):
        raise ValueError("fixed-grid control failed")
    ref = np.loadtxt(reference)[:, 1]
    t = np.arange(76)/50
    rate = slope(t, ref)
    rows, curves = [], [t]
    for prefix in ("c", "p"):
        previous = np.inf
        for n, limit in zip((64, 128, 256), (0.15, 0.08, 0.04)):
            case = f"{prefix}{n}"
            r = history(case)
            row = inspect(case, r)
            if len(r) != 76:
                rows.append(row + ["", "", "", "", "FAIL"])
                continue
            np.testing.assert_allclose(r["time"], t, rtol=0, atol=1e-10)
            mode = r["mode"]
            growth = slope(t, mode)
            diff = abs(growth/rate - 1)
            err = np.linalg.norm(mode-ref)/np.linalg.norm(ref)
            ok = (row[-1] == "" and mode.min() > 0 and abs(mode[0]-0.01) <= 1e-12
                  and growth > 0 and diff <= limit and err < previous
                  and (n != 256 or err <= 0.05))
            rows.append(row + [growth, diff, mode[-1], err, "PASS" if ok else "FAIL"])
            previous = err
            if prefix == "p":
                curves.extend([mode, r["peak_ky"]])
    write("slabs.csv", HEADER + " slope slope_error M_end curve_error verdict", rows)
    write("slab_modes.csv", "t M64 ky64 M128 ky128 M256 ky256", zip(*curves))
    for group in (rows[:3], rows[3:]):
        print(group[0][0][0], "PASS" if all(r[-1] == "PASS" for r in group) else "FAIL")


def moving():
    rows = []
    timeline = []
    for case in ("constant", "adapt"):
        r = history(case)
        np.testing.assert_allclose(r["time"], np.arange(541)/675, rtol=0, atol=1e-9)
        np.testing.assert_array_equal(r["cells"], 480*270 + r["splits"] - r["merges"])
        row = inspect(case, r)
        rows.append(row + [int(r[k][-1]) for k in ("splits", "merges")] +
                    [int(r["cells"].min()), int(r["cells"].max()),
                     "PASS" if row[-1] == "" else "FAIL"])
        if case == "adapt":
            timeline = [[i, r["time"][i], *[int(r[k][i]) for k in ("cells", "splits", "merges")]]
                        for i in range(0, len(r), 10)]
    write("cell_edits.csv", "frame time cells splits merges", timeline)
    write("moving_digits.csv", HEADER + " splits merges least most verdict", rows)
    for row in rows:
        print(row[0], row[-1])
    compare = []
    for i in range(0, 541, 135):
        fixed = np.fromfile(f"results/b2160/rho{i:04}.bin", "<f4").reshape(1080, 1920)[::-1]
        a, b = [np.frombuffer(subprocess.check_output(
            ["results/paint", f"results/{case}/cells{i:04}.bin"]), "<f8").reshape(1080, 1920)
                for case in ("constant", "adapt")]
        compare.append([i, i/675, abs(a-fixed).mean(), abs(b-fixed).mean(), abs(a-b).mean()])
    write("mesh_comparison.csv", "frame t constant_vs_fixed adapt_vs_fixed constant_vs_adapt", compare)


if __name__ == "__main__":
    ladder(Path(sys.argv[1]))
    if "--digits" in sys.argv:
        moving()
