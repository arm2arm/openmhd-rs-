"""Reproduce the geometry and field decisions, including both failed exits."""

import json
from math import isfinite

from graded_controls import DISC, HERE, ORIGINAL, digest, require, verify


def read(mode):
    base = HERE / "graded"
    lines = (base / (mode + ".log")).read_text().splitlines()
    receipt = (base / (mode + ".receipt")).read_text().splitlines()
    legacy = HERE.parent / "fivefold/movie_rows" / (mode + ".jsonl")
    checkpoint = json.loads(legacy.read_text().splitlines()[0])["checkpoint"]
    wrapper = digest((HERE / "graded.sh").read_bytes())
    require(wrapper + "  solver" in receipt and receipt[-1] == "status 1", mode)
    require(lines[:2] == [DISC + "  disc", ORIGINAL + "  original"], mode)
    require(lines[4].split()[:5] == ["ROW", "0", "0", "0", "227521"]
            and lines[5].startswith("SAVED 0 ") and lines[6] == "feedback " + mode
            and lines[7] == "legacy_sha256 " + checkpoint, mode)
    require(lines[-2:] == ['Error: "FAIL magnetic resolution"', "frame unchanged"], mode)
    require(lines.count("NO CONFIRMED VIOLATION") == 1, mode)
    data = {}
    for line in lines[8:-2]:
        if line == "NO CONFIRMED VIOLATION":
            continue
        key, value = line.split()
        require(key not in data, key)
        if key.endswith("_sha256"):
            require(len(bytes.fromhex(value)) == 32, key)
            data[key] = value
        else:
            require(isfinite(float(value)), key)
            data[key] = float(value)
    require(data["disc_cells"] == 100_000 and 0 < data["ambient_cells"] < 1_000_000
            and data["gas_cells"] == data["disc_cells"] + data["ambient_cells"], mode)
    for phase in ("disc", "ambient"):
        lo, mid, hi = [data[phase + "_" + key] for key in ("min", "median", "max")]
        require(0 < lo <= mid <= hi <= 256, phase)
    require(all(data[k] == 0 for k in ("opposite", "diameter_failed", "diameter_unresolved",
                                        "disc_over", "ambient_over", "overfull", "active_overfull",
                                        "singular_gradient", "failed_fits", "analytic_ambient_nonzero")),
            "geometry or clearance")
    require(data["volume_relative_error"] <= 1e-9 and data["wall_faces"] > 0
            and data["transition_faces"] > 0, "box")
    require(abs(data["analytic_peak_uG"] / 0.1 - 1) <= 0.01
            and data["analytic_max_pressure_ratio"] < 1 and data["analytic_ambient_max_ratio"] == 0,
            "analytic start")
    require(abs(data["fit_peak_uG"] / 0.1 - 1) > 0.01 and data["vector_l1"] > 0.1
            and abs(data["energy_ratio"] - 1) > 0.1 and data["fit_max_pressure_ratio"] >= 1
            and data["ambient_energy_over_reference"] >= 0.01
            and min(data["fit_ls_l1"], data["fit_face_l1"]) > 0.1, "recorded failed criteria")
    return data


def main():
    verify(json.loads((HERE / "graded/controls.json").read_bytes()))
    a, b = read("thermal"), read("kinetic")
    require(a.pop("input_sha256") != b.pop("input_sha256"), "feedback state")
    for field in ("bodies", "disc_tuples", "gas", "field", "sites", "ids", "ordered_counts", "atmosphere"):
        require(a[field + "_sha256"] == b[field + "_sha256"], field)
    require(a == b, "paired diagnostic mismatch")
    print("| Population | Cells | Minimum | Median | Maximum | Above 256 |")
    print("|:---|---:|---:|---:|---:|---:|")
    for phase in ("disc", "ambient"):
        print(f"| {phase} | " + " | ".join(f"{a[phase+'_'+k]:g}"
              for k in ("cells", "min", "median", "max", "over")) + " |")
    print()
    print(f"Both starts FAIL the field screen with peak {a['fit_peak_uG']:.6g} μG, "
          f"vector L1 {a['vector_l1']:.6g} and energy ratio {a['energy_ratio']:.6g}.")
    print(f"The fitted gradient and face divergence ratios are {a['fit_ls_l1']:.5g} and {a['fit_face_l1']:.5g}.")
    print(f"Atmospheric magnetic energy is {a['ambient_energy_over_reference']:.5g} times the reference energy "
          f"and the largest atmospheric magnetic to thermal pressure ratio is {a['fit_ambient_max_ratio']:.5g}.")


if __name__ == "__main__":
    main()
