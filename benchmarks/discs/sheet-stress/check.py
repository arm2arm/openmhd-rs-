#!/usr/bin/env python3
"""Check prerequisites and replay the short sheet-stress histories.

Run `python3 -B check.py release ROWS` to print the two pilot arguments
after checking the linear, transport and stress controls. Run with
`all ROWS` to also audit the two pilots. ROWS holds the three test logs
by exact name and the two example logs g53.txt and g2.txt.
"""

import argparse
import math
from pathlib import Path
import re
import subprocess
import sys


HERE = Path(__file__).resolve().parent
PILOTS = {"g53": 5 / 3, "g2": 2.0}
STRESSES = "reynolds maxwell gravity viscous".split()
COLUMNS = ("t steps density pressure q reynolds maxwell gravity viscous alpha "
           "kinetic magnetic potential cooled rho_min p_min budget net_gravity "
           "gravity_balance mean_b centred face").split()
MEANS = ("start end pressure q reynolds maxwell gravity viscous alpha weighted "
         "prediction shear_power cooling_law cooling storage residual").split()


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def close(got, target, label):
    require(abs(got - target) < 1e-11, f"{label} measured {got}, expected {target}")


def control(directory, name, prefix=""):
    lines = (directory / f"{name}.txt").read_text().splitlines()
    runs = [i for i, line in enumerate(lines) if line.startswith("running ")]
    ends = [i for i, line in enumerate(lines) if line.startswith("test result:")]
    require(len(runs) == len(ends) == 1 and runs[0] < ends[0]
            and lines[runs[0]] == "running 1 test"
            and lines[ends[0]].startswith("test result: ok. 1 passed; 0 failed; 0 ignored;"),
            f"{name} needs exactly one successful test")
    body = lines[runs[0] + 1:ends[0]]
    label = f"test {prefix}{name} ... "
    require(sum(line.startswith(label) for line in body) == 1, f"wrong control for {name}")
    rows = [line.removeprefix(label).strip() for line in body if line.strip()]
    require(rows and rows[-1] == "ok", f"missing success for {name}")
    return rows[:-1]


def release(directory):
    linear = HERE.parent / "sheet-instability"
    subprocess.run([sys.executable, "-B", str(linear / "check.py"), "all", str(linear / "rows")],
                   check=True, stdout=subprocess.DEVNULL)
    transport = HERE.parent / "sheet-transport" / "rows"
    for name in ("fourier_symbols_and_heat_recovery", "sliding_cell_heating_and_pair_balance"):
        control(transport, name, "shearing::transport::tests::")
    for name in ("circular_modes_thermalize_without_external_work",
                 "diffusion_restart_boost_and_rollback", "ideal_defaults_and_invalid_coefficients",
                 "laminar_viscous_heating_matches_seam_work"):
        control(transport, name)
    for name, labels in [
        ("oblique_stress_and_mean_q", ["OBLIQUE -2 ", "OBLIQUE 2 "]),
        ("nonuniform_time_windows", ["WINDOW "]),
        ("laminar_cooling_balance", ["BALANCE ", "BALANCE "]),
    ]:
        rows = control(directory, name)
        require(len(rows) == len(labels) and all(row.startswith(label)
                for row, label in zip(rows, labels)), f"incomplete output for {name}")


def parse(line, marker, keys):
    parts = line.split()
    require(len(parts) == len(keys) + 1 and parts[0] == marker, f"invalid {marker} record")
    row = dict(zip(keys, map(float, parts[1:])))
    require(all(map(math.isfinite, row.values())), f"nonfinite {marker} record")
    return row


def initial(row, gamma):
    k = math.tau / 8
    # Two distinct real modes with angular wavevectors k(-2,1) and k(1,1).
    gravity = math.pi * 0.2 / (2 * k)
    expected = {
        "pressure": 1 / gamma,
        "q": 1 / (math.pi * 0.2),
        "reynolds": (-0.05 * 0.04 + 0.03 * 0.025) / 2,
        "viscous": 0.0015,
        "gravity": gravity * (-2 * 0.04**2 / 5**1.5 + 0.02**2 / 2**1.5),
        "potential": -gravity * (0.04**2 / math.sqrt(5) + 0.02**2 / math.sqrt(2)),
        "kinetic": (0.05**2 + 0.03**2 + 0.04**2 + 0.025**2) / 4,
        "cooled": 0,
    }
    for key, target in expected.items():
        close(row[key], target, f"initial {key}")


def check_row(row, index, gamma):
    require(row["steps"] == 4 * index and row["t"] == index / 16, "wrong sample epoch")
    require(min(row[key] for key in ["p_min", "rho_min", "q", "pressure"]) > 0
            and row["kinetic"] >= 0, "invalid state")
    require(abs(row["density"] - 1) < 1e-10
            and 0 <= row["budget"] < 1e-10 and 0 <= row["net_gravity"] < 1e-10
            and abs(row["gravity_balance"]) < 1e-5, "failed budget or gravity check")
    require(all(row[key] == 0 for key in ["magnetic", "maxwell", "mean_b", "centred", "face"]),
            "nonzero magnetic data in hydrodynamic pilot")
    stress = math.fsum(row[key] for key in STRESSES)
    close(row["alpha"], stress / (1.5 * gamma * row["pressure"]), "instantaneous alpha")


def window(rows, gamma, recorded):
    first, last = rows[0], rows[-1]
    duration = last["t"] - first["t"]

    def energy(r):
        return r["pressure"] / (gamma - 1) + r["kinetic"] + r["magnetic"] + r["potential"]

    # All epochs were checked above. For equally spaced samples use
    # half-weight endpoints rather than the solver's pairwise quadrature.
    means = {"start": first["t"], "end": last["t"]}
    for key in [*STRESSES, "alpha", "pressure", "q"]:
        interior = math.fsum(r[key] for r in rows[1:-1])
        means[key] = (interior + (first[key] + last[key]) / 2) / (len(rows) - 1)
    stress = math.fsum(means[key] for key in STRESSES)
    means["weighted"] = stress / (1.5 * gamma * means["pressure"])
    means["prediction"] = 4 / (9 * gamma * (gamma - 1) * 20)
    means["shear_power"] = 1.5 * stress
    means["cooling_law"] = means["pressure"] / ((gamma - 1) * 20)
    means["cooling"] = (last["cooled"] - first["cooled"]) / duration
    means["storage"] = (energy(last) - energy(first)) / duration
    means["residual"] = means["storage"] + means["cooling"] - means["shear_power"]
    for key in MEANS:
        close(recorded[key], means[key], f"window {key}")
    require(means["cooling"] > 0 and abs(means["cooling_law"] / means["cooling"] - 1) < 0.001
            and abs(means["residual"]) < 0.1 * means["cooling"], "failed window energy check")
    return means


def replay(directory, name, gamma):
    lines = (directory / f"{name}.txt").read_text().strip().splitlines()
    require(len(lines) == 40 and lines[0] == f"RUN {name} 32"
            and lines[1].split() == ["COLUMNS", *COLUMNS]
            and lines[35].split() == ["MEANS", *MEANS]
            and re.fullmatch(r"COMPLETE [0-9a-f]{64}", lines[39]), f"incomplete {name}")
    rows = [parse(line, "ROW", COLUMNS) for line in lines[2:35]]
    initial(rows[0], gamma)
    for i, row in enumerate(rows):
        check_row(row, i, gamma)
        if i:
            require(row["cooled"] > rows[i - 1]["cooled"], "cooling must increase")
    windows = (rows[:17], rows[16:], rows)
    return [window(block, gamma, parse(line, "WINDOW", MEANS))
            for block, line in zip(windows, lines[36:39])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("release", "all"))
    parser.add_argument("rows", type=Path)
    args = parser.parse_args()
    release(args.rows)
    if args.phase == "release":
        print(*PILOTS, sep="\n")
        return
    results = {name: replay(args.rows, name, gamma) for name, gamma in PILOTS.items()}
    keys = ("q", "alpha", "weighted", "prediction", "shear_power", "cooling", "storage", "residual")
    print("| Case | Window | Q | Mean α | Weighted α | α_eq | Shear power | Cooling | Storage | Residual |")
    print("| --- | --- |" + " ---: |" * len(keys))
    for name, windows in results.items():
        for w in windows:
            values = " | ".join(f"{w[k]:.6g}" for k in keys)
            print(f"| {name} | {w['start']:g}–{w['end']:g} | {values} |")


if __name__ == "__main__":
    main()
