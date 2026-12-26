"""Replay the three checks of PROTOCOL.md. Usage: python3 check.py rows"""

import csv
import math
import sys
from pathlib import Path

from profiles import common_factor, fit, ratio, resolved, rms

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "gravitoturbulence"))
import judge  # noqa: E402

STOKES = {"e": 0.01, "f": 0.03, "d": 0.1, "g": 1.0, "w": 0.1}
FOUR = "efdg"


def measurements(folder=HERE):
    """Check coverage before computing a verdict, including the two windows of D."""
    windows = {(n, 100) for n in FOUR} | {("w", 50), ("d", 50)}
    found, gas = {}, {}
    with open(folder / "layers.tsv") as file:
        for record in csv.DictReader(file, delimiter="\t"):
            name = record.pop("run")
            row = {k: float(v) for k, v in record.items()}
            key = name, row["start"]
            if key not in windows or key in found or any(not math.isfinite(v) or v <= 0 for v in row.values()):
                raise ValueError(f"invalid or duplicate measurement {key}")
            if (row["end"] != 2 * row["start"] or row["pictures"] != row["start"] / 2 + 1
                    or row["stokes"] != STOKES[name]
                    or not math.isclose(row["dust_height"] / row["gas_height"], row["ratio"], rel_tol=2e-5)):
                raise ValueError(f"inconsistent measurement {key}")
            found[key] = row
    if found.keys() != windows:
        raise ValueError(f"missing windows {windows - found.keys()}")
    for line in (folder / "gas.tsv").read_text().splitlines():
        name, *values = line.split()
        profile = list(map(float, values))
        if (name not in set(FOUR) or name in gas or len(profile) != 60
                or any(not math.isfinite(v) or v < 0 for v in profile)):
            raise ValueError(f"invalid gas profile {name}")
        row = found[name, 100]
        if (not math.isclose(rms(profile), row["gas_height"], rel_tol=2e-5)
                or not math.isclose(fit(profile, row["ratio"]), row["xi2"], rel_tol=2e-5)):
            raise ValueError(f"gas profile disagrees with layer measurement {name}")
        gas[name] = profile
    if gas.keys() != set(FOUR):
        raise ValueError("incomplete gas profiles")
    return found, gas


def energy(history):
    """Absolute energy residual since t = 20 divided by cooling, and worst relative mass drift."""
    late = [row for row in history if row["time"] >= 20]

    def change(key):
        return late[-1][key] - late[0][key]

    work = judge.SHEAR * judge.integral(late, judge.stress)
    error = change("energy") + change("owed") + change("cooled") - change("added") - work
    masses = [max(abs(row[key] / history[0][key] - 1) for row in history) for key in ("mass", "dust")]
    return abs(error) / change("cooled"), max(masses)


def stress(history, start, end):
    late = [row for row in history if start <= row["time"] <= end]
    return judge.integral(late, judge.stress) / judge.integral(late, lambda row: row["pressure"])


def main(folder):
    found, gas = measurements()
    failures = []

    def show(name, value, limit):
        if not value < limit:
            failures.append(name)
        print(f"{name}: {value:.2e}, limit {limit}: {'pass' if value < limit else 'FAIL'}")

    history = {}
    for name in STOKES:
        end = 100 if name == "w" else 200
        rows = judge.read(folder, name, end)
        if (len(rows) != end * 10 + 1 or any(row["time"] != i / 10 for i, row in enumerate(rows))
                or any(not math.isfinite(v) for row in rows for v in row.values())):
            raise ValueError(f"run {name} has missing or invalid history")
        history[name] = rows
        error, mass = energy(rows)
        show(f"run {name}, energy", error, 0.05)
        show(f"run {name}, mass", mass, 1e-9)

    narrow_runs = {name: found[name, 100] for name in FOUR}
    included = [n for n, row in narrow_runs.items() if resolved(row)]
    if len(included) < 2:
        print("layers: no result, fewer than two resolved runs")
        failures.append("resolution")
    else:
        factor = common_factor(narrow_runs.values())
        print(f"resolved: {' '.join(included)}, (1 + alpha_z) / alpha_z = {factor:.2f}")
        for name, row in narrow_runs.items():
            value = ratio(gas[name], factor * row["stopping"])
            const = 1 / math.sqrt(1 + factor * row["stopping"])
            print(f"run {name}: ratio {row['ratio']:.3f}, Eq. 12 {value:.3f}, Eq. 35 {const:.3f}")
            if resolved(row):
                show(f"layers, run {name}", abs(value / row["ratio"] - 1), 0.15)
            else:
                print(f"run {name} not resolved")

    wide, narrow = found["w", 50], found["d", 50]
    for key in ("gas_height", "dust_height"):
        show(f"width, {key}", abs(wide[key] / narrow[key] - 1), 0.15)
    pull = [stress(history[name], 50, 100) for name in "wd"]
    show("width, stress / pressure", abs(pull[0] / pull[1] - 1), 0.2)
    print("FAIL" if failures else "PASS")
    print()
    print("| Run | Window | St at midplane | Gas | Dust | Dust in cells | α_z | Stress / pressure | ⟨w²⟩ | Peak dust / gas |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for name, start in [(n, 100) for n in FOUR] + [("d", 50), ("w", 50)]:
        row, end = found[name, start], 2 * start
        cells = row["dust_height"] / row["cell"]
        alpha = 1 / (row["xi2"] / row["stopping"] - 1)
        peak = max(r["dustiest"] for r in history[name] if start <= r["time"] <= end)
        print(f"| {name.upper()} | {start}–{end} | {row['stopping']:.5f} | {row['gas_height']:.3f} |"
              f" {row['dust_height']:.3f} | {cells:.2f} | {alpha:.4f} | {stress(history[name], start, end):.4f} |"
              f" {row['w2']:.4f} | {peak:.3f} |")
    return bool(failures)


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
