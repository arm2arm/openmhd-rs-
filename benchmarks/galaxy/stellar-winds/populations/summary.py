"""Print the README tables from linear-image and whole-catalogue measurements."""
import json
from math import log10
from pathlib import Path
import sys


def changes(new, old):
    return " | ".join(f"{100*(a/b-1):+.2f}%" for a, b in zip(new, old))


def tables(data):
    cases = data["cases"]
    print("| Case | View | F555W | F438W | F336W | Δ(U−B) |")
    print("|---|---|---:|---:|---:|---:|")
    for case, row in cases.items():
        for view, maps in row["views"].items():
            direct = maps["direct"]
            diff = changes(direct["lnu"], direct["legacy_lnu"])
            _, b, u = direct["ratio"]
            print(f"| {case} | {view} | {diff} | {-2.5*log10(u/b):+.3f} |")
    print()
    print("| Case | Change | F555W | F438W | F336W |")
    print("|---|---|---:|---:|---:|")
    for case, row in cases.items():
        old = row["legacy_stellar"]
        for label, flux in [("SSP interpolation", row["fixed_age_z_stellar"]),
                            ("Old profiles", row["luminosity"]["stellar"]),
                            ("Nebula", row["luminosity"]["intrinsic"]),
                            ("Cloud", row["luminosity"]["cloud"])]:
            print(f"| {case} | {label} | {changes(flux, old)} |")
            old = flux


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("measurements.json")
    tables(json.loads(path.read_text()))
