#!/usr/bin/env python3
"""Replay the k_z = 0 fractions and check endpoint reductions against sample histories."""
import json
import math
import re

from audit import ROOT
from check import PILOTS, read, require
from heat import compare


def fraction(record, expected):
    energy, flat = record["energy"], record["vertical_mean_energy"]
    require(math.isfinite(energy) and 0 <= flat <= energy and
            math.isclose(energy, expected, rel_tol=6e-12, abs_tol=1e-14), "inconsistent energy")
    require(0 <= record["max_difference"] < 1e-11, "endpoint mismatch")
    return flat / energy if energy else 0.


def replay(version):
    root = ROOT / version
    manifest = json.loads((root / "manifest.json").read_text())["records"]
    reduced = json.loads((root / "endpoints.json").read_text())
    expected = set()
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}"
        if version == "heat" and key != "m16s29":
            continue
        for part, t0, t1 in [("pilots", 0, 10), ("extensions", 10, 60)]:
            name = part + "/" + key
            expected.add(name)
            item = reduced[name]
            receipt = manifest[name + ".txt"]
            row = read(root / (name + ".txt"), case, n, seed, t0, t1)[0][-1]
            digest = item["cells_sha256"]
            require(re.fullmatch(r"[a-f0-9]{64}", digest), "invalid cell fingerprint")
            if version != "v4":
                require(receipt["cells_sha256"] == digest, "wrong cell payload")
            require(abs(item["energy_residual"]-row["total"]) < 2e-11, "endpoint ledger changed")
            f = fraction(item, row["energy"])
            if case == "turbulent" and t1 == 60 and version not in ("heat", "reference"):
                print(f"| {version} | {n} | {seed} | {item['energy']:.5g} | {f:.1%} |")
    require(expected == set(reduced), "missing or extra endpoint")
    return reduced


def main():
    print("| Version | N | Seed | Final E | Fraction independent of height |")
    print("| --- | ---: | ---: | ---: | ---: |")
    data = {label: replay(label) for label in ("v4", "v5", "v6", "v7", "heat", "reference")}
    for key, repeat in data["heat"].items():
        original = data["v4"][key]
        require(repeat.keys() == original.keys() and all(repeat[k] == original[k] for k in repeat
                                                        if k != "energy_residual"),
                "accounting changed a physical endpoint")
    for part, t0, t1 in [("pilots", 0, 10), ("extensions", 10, 60)]:
        key = part + "/h12s11"
        reference = read(ROOT / "v4" / (key + ".txt"), "hydro", 12, 11, t0, t1)[0]
        for version in ("v5", "v6", "v7"):
            compare(reference, read(ROOT / version / (key + ".txt"), "hydro", 12, 11, t0, t1)[0])
            require(data[version][key]["cells_sha256"] == data["v4"][key]["cells_sha256"],
                    "the zero-field control changed")
    for key, repeat in data["reference"].items():
        original = data["v4"][key]
        require(repeat.keys() == original.keys() and all(repeat[k] == original[k] for k in repeat
                                                        if k != "energy_residual"),
                "integrated build changed a physical endpoint")
    all_states = [row for cases in data.values() for row in cases.values()]
    error = max(row["max_difference"] for row in all_states)
    print(f"\n{len(all_states)} endpoints. Maximum absolute difference {error:.4g}.")
    print("The zero-field control agrees across all four magnetic methods.")


if __name__ == "__main__":
    main()
