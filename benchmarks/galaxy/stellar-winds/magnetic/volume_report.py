"""Audit one volume-based proposal without treating site counts as a mesh test."""

import json
import re
from pathlib import Path
import sys

from atmosphere_report import ROOT, read, rejected
from graded_controls import require
from layered_report import record


REVISION = "5b9ea66a438376ff798557aeed084dec11b75f41"
BINARY = "4c96d2f9ed42ac8336d9da95f9bd03d09e1bf877ce80348c6915436eac764a32"
TEST = "models::graded::readiness::volume_atmosphere_budget"
CONTROLS = {
    "cost": "tests::exhausting_the_site_budget_is_an_error",
    "envelope": "tests::envelope_matches_an_exhaustive_search",
    "bins": "tests::boundary_between_bin_sizes_does_not_hide_conflicts",
    "thin": "readiness::thin_column_envelope",
    "sparse": "readiness::sparse_envelope_unchanged",
    "raw": "readiness::floor_cannot_hide_invalid_raw_pitch",
}
TARGET = ROOT / "volume-budget.json"


def collect(base):
    records = {case: record(base, "laycostck" + REVISION[:7], case) for case in CONTROLS}
    records["build"] = record(base, "laycostpre" + REVISION[:7], "build")
    records["sites"] = record(base, "laycost" + REVISION[:7], "atmosphere")
    verify_controls(records)
    with TARGET.open("x") as f:
        json.dump(records, f, indent=2)
        f.write("\n")


def verify_controls(records):
    for case, suffix in CONTROLS.items():
        name = "models::graded::" + suffix
        entry = records[case]
        require(entry["workflow"] == f"oc3-laycostck{REVISION[:7]}-{case}.1"
                and entry["status"] == "finished" and entry["receipt"].splitlines()[-1] == "status 0"
                and BINARY + "  solver" in entry["receipt"].splitlines()
                and name + ": test" in records["build"]["progress"].splitlines()
                and "test " + name + " ... ok" in entry["progress"].splitlines()
                and "test result: ok. 1 passed; 0 failed;" in entry["progress"], name)


def main():
    if len(sys.argv) == 2:
        collect(Path(sys.argv[1]))
    verify_controls(json.loads(TARGET.read_bytes()))
    run, counts = read("volume", REVISION, BINARY, TEST)
    require(counts["disc_sites"] == 2_181_464 and counts["below_half_original_mass_target"] == 2_148_648,
            "changed disc")
    print("All six atmosphere controls passed.")
    if run["status"] == "failed":
        rejected(run, counts)
        print("The volume-based rule stopped at 999,999 sites without completing the atmosphere.")
    else:
        n = counts["atmospheric_points_retained"]
        require(run["status"] == "finished" and run["receipt"].splitlines()[-1] == "status 0"
                and "test result: ok. 1 passed; 0 failed;" in run["progress"]
                and "SITES ONLY" in run["progress"].splitlines()
                and 0 < n <= 999_999, "incomplete atmosphere")
        pin, = re.findall(r"^atmosphere_sha256 ([a-f0-9]{64})$", run["progress"], re.MULTILINE)
        print(f"The volume-based rule produced {n:,} atmospheric sites and {n + counts['disc_sites']:,} total gas sites.")
        print(f"The ordered atmospheric coordinates have SHA-256 `{pin}`.")


if __name__ == "__main__":
    main()
