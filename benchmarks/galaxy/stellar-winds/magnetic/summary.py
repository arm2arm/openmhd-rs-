"""Reduce the two initial-data experiments. No evolution is run here."""
import json
import math
from pathlib import Path


def load(folder, case):
    path = Path(folder)
    source = (Path("../fivefold/movie_rows") / (case + ".jsonl")).read_text()
    expected = json.loads(source.splitlines()[0])["checkpoint"]
    raw = (path / (case + ".log")).read_text().splitlines()
    receipt = (path / (case + ".receipt")).read_text().splitlines()
    data = dict(line.split() for line in raw if len(line.split()) == 2)
    if data["input_sha256"] != expected:
        raise ValueError(f"{case} input differs from archived frame zero")
    if len(bytes.fromhex(data["field_sha256"])) != 32:
        raise ValueError("invalid field digest")
    peak, energy, ratio, ambient, speed = [float(data[key]) for key in (
        "analytic_peak_uG", "analytic_energy_J", "max_magnetic_over_gas",
        "ambient_max_magnetic_over_gas", "max_alfven_km_s",
    )]
    if not (all(math.isfinite(x) for x in (peak, energy, ratio, ambient, speed))
            and peak > 0 and energy > 0 and ratio >= ambient >= 0 and speed > 0):
        raise ValueError("invalid seed diagnostics")
    pressure = ratio < 1 and (folder == "first" or ambient == 0)
    if abs(peak / 0.1 - 1) > 0.01:
        raise ValueError("under-sampled analytic peak")
    if pressure:
        if receipt[-1] != "status 0" or raw[-1] != "COMPLETE":
            raise ValueError("missing successful completion")
    elif receipt[-1] != "status 1" or "requires equilibrium review" not in raw[-1]:
        raise ValueError("unaccounted pressure failure")
    return (data["field_sha256"], data["driver_sha256"], peak, energy,
            ratio, ambient, speed, pressure, data.get("field_cells", "unrecorded"))


def pair(folder, height):
    a, b = [load(folder, case) for case in ("thermal","kinetic")]
    if a != b:
        raise ValueError("thermal and kinetic field samples disagree")
    _, _, peak, energy, ratio, ambient, speed, passed, count = a
    verdict = "pass" if passed else "FAIL"
    print(f"| {height} | {count} | {peak:.7f} | {energy:.5e} | {ratio:.6g} | "
          f"{ambient:.6g} | {speed:.5g} | {verdict} |")


if __name__ == "__main__":
    print("| H (pc) | Cells with B | Peak (μG) | Energy (J) | Max pressure ratio | "
          "Ambient max | Max Alfvén speed (km/s) | Input check |")
    print("|---:|---:|---:|---:|---:|---:|---:|:---|")
    pair("first", 600)
    pair("second", 125)
