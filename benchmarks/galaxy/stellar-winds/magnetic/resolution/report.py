"""Audit the archived full-galaxy diagnostic and print the matched pair."""
from hashlib import sha256
import json
from math import isclose, isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(mode):
    rows = (HERE / (mode + ".log")).read_text().splitlines()
    receipt = (HERE / (mode + ".receipt")).read_text().splitlines()
    runner = sha256((HERE.parent / "resolution.sh").read_bytes()).hexdigest()
    if runner + "  solver" not in receipt or rows.count("field.seed: OK") != 2:
        raise ValueError("runner or field checksum")
    first = (HERE.parent.parent / "fivefold/movie_rows" / (mode + ".jsonl")).read_text().splitlines()[0]
    start = next(i for i, line in enumerate(rows) if line.startswith("input_sha256 "))
    if rows[start] != "input_sha256 " + json.loads(first)["checkpoint"]:
        raise ValueError("changed frame zero")
    if rows[start+1] != "field_sha256 e57aee83647a8d52dff5877cf7fa7a086b55879616e8cd918677eeae7d8adb08":
        raise ValueError("changed A")
    data = {}
    rejected = 0
    for line in rows[start+2:]:
        if line.startswith("REJECT "):
            rejected += int(line.split()[-1])
        elif not line.startswith(("Error:", "field.seed:", "PASS ")):
            key, value = line.split()
            if key in data or not isfinite(float(value)) or float(value) < 0:
                raise ValueError(line)
            data[key] = float(value)
    if (rejected != data["failed_fits"] or data["gas_cells"] != 227521
            or not isclose(data["fit_energy_J"] / data["analytic_energy_J"],
                           data["energy_ratio"], rel_tol=1e-13)):
        raise ValueError("inconsistent count or energy")
    ok = (not rejected and abs(data["fit_peak_uG"] / 0.1 - 1) <= 0.01
          and data["vector_l1"] <= 0.1 and abs(data["energy_ratio"] - 1) <= 0.1
          and data["fit_max_pressure_ratio"] < 1 and data["ambient_energy_over_reference"] < 0.01
          and max(data["fit_ls_l1"], data["fit_face_l1"]) <= 0.1)
    if (receipt[-1] != f"status {int(not ok)}"
            or ('PASS magnetic resolution' if ok else 'Error: "FAIL magnetic resolution"') not in rows):
        raise ValueError("inconsistent verdict")
    return data, ok


if __name__ == "__main__":
    a, b = [read(case) for case in ("thermal", "kinetic")]
    if a != b:
        raise ValueError("unmatched diagnostics")
    data, ok = a
    print("| Field | Peak (μG) | Energy (J) | Max ambient pressure ratio | Gradient L1 | Face L1 |")
    print("|:---|---:|---:|---:|---:|---:|")
    for title, key in [("Analytic", "analytic"), ("Partial curl", "fit")]:
        values = [data[key + "_" + suffix] for suffix in
                  ("peak_uG", "energy_J", "ambient_max_ratio", "ls_l1", "face_l1")]
        print(f"| {title} | " + " | ".join(f"{x:.6g}" for x in values) + " |")
    print()
    print("Both cases " + ("pass" if ok else "FAIL") +
          f" with {data['failed_fits']:.0f} rejected stencils, vector L1 {data['vector_l1']:.5f}, "
          f"energy ratio {data['energy_ratio']:.5f} and atmospheric energy "
          f"{data['ambient_energy_over_reference']:.5f} times the total reference energy.")
    fraction = data["ambient_energy_over_reference"] / data["energy_ratio"]
    print(f"The atmosphere contains {fraction:.2%} of the partial curl's magnetic energy.")
