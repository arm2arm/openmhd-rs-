#!/usr/bin/env python3
"""Replay the comparison from the unrounded driver rows and the stellar rings."""
import csv
from hashlib import sha256
import json
from math import fsum, isfinite
from pathlib import Path
import sys


def verify(path, archive=Path(__file__).resolve().parent):
    case = json.loads((archive / "evidence.json").read_text())["cases"][path.stem]
    # The first 23 columns reproduce the driver history exactly. The final
    # column of each data row reproduces the separate frame manifest.
    lines = path.read_text().splitlines()
    history = "".join("\t".join(line.split("\t")[:23])+"\n" for line in lines)
    manifest = "".join(f"{line.split()[-1]}  frames/frame-{i:04d}.bin\n"
                       for i, line in enumerate(lines[1:]))
    manifest += f'{case["history_sha256"]}  history.tsv\n{case["restart_sha256"]}  frames/restart.bin\n'
    for name, data in [("history", history), ("manifest", manifest)]:
        if sha256(data.encode()).hexdigest() != case[name+"_sha256"]:
            raise ValueError(f"{path}: changed {name}")
    with path.open() as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    for i, row in enumerate(rows):
        if len(bytes.fromhex(row["sha256"])) != 32:
            raise ValueError(f"{path}: invalid frame hash")
        for key in row.keys() - {"sha256"}:
            row[key] = float(row[key])
            if not isfinite(row[key]):
                raise ValueError(f"{path}: nonfinite {key}")
        if (row["frame"] != i or abs(row["gyr"] - .005*i) > 1e-12
                or (i and row["steps"] <= rows[i-1]["steps"])):
            raise ValueError(f"{path}: incomplete or unordered measurements")
        if min(row[k] for k in ("sfr", "up", "down", "fast", "in", "pending_J", "spent_J")) < 0:
            raise ValueError(f"{path}: invalid sign")
        row["out"] = row["up"] + row["down"]
        row["net"] = row["out"] - row["in"]
        row["error"] = abs(fsum([row["credited_J"], -row["spent_J"], -row["pending_J"]])) / max(row["credited_J"], 1.)
        if row["error"] > 1e-10 or row["fast"] > row["out"] + 1e-12:
            raise ValueError(f"{path}: invalid energy or fast flux at {i}")
    if len(rows) != 101:
        raise ValueError(f"{path}: incomplete pair")
    return rows


def average(rows, key):
    return fsum((r[key]+s[key])*.5*(s["gyr"]-r["gyr"]) for r, s in zip(rows, rows[1:])) / (
        rows[-1]["gyr"]-rows[0]["gyr"])


def onset(rows, key):
    # 41 samples span 40 intervals of 5 Myr.
    return next((str(i*5) for i in range(len(rows)-40)
                 if min(r[key] for r in rows[i:i+41]) >= .2), "none")


def extent(rows, key):
    return max(abs(r[key]/rows[0][key]-1) for r in rows)


def measures(rows):
    end = rows[-1]
    result = {}
    for key, name in (("sfr", "Instantaneous SFR"), ("up", "Out above"),
                      ("down", "Out below"), ("out", "Out on both sides"),
                      ("fast", "Out above 50 km/s"), ("in", "In on both sides"),
                      ("net", "Net outward")):
        result[name] = f"{average(rows, key):.4f}"
    for direction in ("out", "in"):
        fraction = average(rows, "large_" + direction)/average(rows, direction)
        result[f"Share {direction} from cells wider than 0.5 kpc"] = f"{fraction:.1%}"
    result["Expected locked mass (10⁹ M☉)"] = f'{end["expected_msun"]/1e9:.4f}'
    result["Mass in new stars (10⁹ M☉)"] = f'{end["drawn_msun"]/1e9:.4f}'
    result["Paired kicks"] = f'{end["events"]:.0f}'
    result["Kicked mass (10⁹ M☉)"] = f'{end["launched_msun"]/1e9:.4f}'
    result["Energy reserved to date (J)"] = f'{end["credited_J"]:.5g}'
    result["Energy spent (J)"] = f'{end["spent_J"]:.5g}'
    result["Energy pending (J)"] = f'{end["pending_J"]:.5g}'
    result["Maximum relative wind imbalance"] = f'{max(r["error"] for r in rows):.2e}'
    for key, name in (("mass", "mass"), ("metal_invariant", "corrected metals"),
                      ("energy_budget", "corrected total energy")):
        result[f"Maximum relative change in {name}"] = f"{extent(rows, key):.2e}"
    result["Maximum momentum ratio"] = f'{max(r["momentum_ratio"] for r in rows):.2e}'
    result["Refused cell sources"] = f'{end["refused"]:.0f}'
    result["Cloud mixing cell steps"] = f'{end["mixed"]:.0f}'
    result["Steps"] = f'{end["steps"]:.0f}'
    for key, name in (("a2_all", "all rings"), ("a2_inner", "aligned rings")):
        result[f"First sustained A₂ ≥ 0.2, {name} (Myr)"] = onset(rows, key)
        result[f"Final A₂, {name}"] = f'{end[key]:.3f}'
    return result


if __name__ == "__main__":
    root = Path(sys.argv[1])
    thermal, kinetic = (verify(root / f"{c}.tsv") for c in ("thermal", "kinetic"))
    if thermal[0] != kinetic[0] or thermal[-1]["credited_J"] != 0 or kinetic[-1]["events"] <= 0:
        raise ValueError("unmatched start, nonzero thermal reserve or missing wind events")
    a, b = measures(thermal), measures(kinetic)
    print("| Quantity | Thermal only | With winds |")
    print("|---|---:|---:|")
    for key in a:
        print(f"| {key} | {a[key]} | {b[key]} |")
