"""Link the layered diagnostics to the sealed build and 12 individual controls."""

import json
from pathlib import Path
import sys

from graded_controls import HERE, ORIGINAL, digest, require
from layered_report import EXPECTED, record
from volume_report import CONTROLS, ROOT


REV = "7f01c6e9c02cc052b012fe304c5d28d71892bece"
ARCHIVE = "3c1cacc250dbf981fba1d3cf8239308a753a4a1e4a9bf7db74618db95147b732"
LIBRARY = "393ff2f6f07fc4a6705fa5182104250388bd3e92c40dc9a7269123e516a4cca4"
MAGNETIC = "f865964786436a735eb0ad4f6ebf9c957750dca611458a50c4f11bedc78bc765"
TARGET = ROOT / "frame-controls.json"
MODES = ("thermal", "kinetic")
FRAME = "models::graded::readiness::frame::"
MAG = {
    "polynomial": "quadratic_curl_on_irregular_points",
    "planar": "a_planar_stencil_cannot_determine_the_curl",
    "divergence": "linear_divergence_interior",
}
LIB = {"layercost" if k == "cost" else k: v for k, v in EXPECTED["laylib"].items()}
LIB.update({k: "models::graded::" + v for k, v in CONTROLS.items()})
GROUPS = {"lfrmag": ("magnetic_start", MAG), "lfrlib": ("galaxy_sim", LIB)}


def checked(row, task, solver):
    require(row["workflow"] == task and row["status"] == "finished", task)
    receipt = row["receipt"].splitlines()
    require(solver + "  solver" in receipt and receipt[-1] == "status 0", task)
    return row["progress"].splitlines()


def verify(rows):
    require(set(rows) == {"build", *LIB, *MAG} and len(rows) == 13, "control inventory")
    pilot = checked(rows["build"], "oc3-lfrpre" + REV[:7] + "-build.1",
                    digest((ROOT / "frame-preflight.sh").read_bytes()))
    require(pilot[:2] == [REV, ARCHIVE] and pilot[-1] == "verified", "preflight")
    binary = {line.split()[1]: line.split()[0] for line in pilot[2:6]}
    require(set(binary) == {"galaxy_sim", "magnetic_start", "original", "runner"}
            and binary["galaxy_sim"] == LIBRARY and binary["magnetic_start"] == MAGNETIC
            and binary["original"] == ORIGINAL
            and binary["runner"] == digest((HERE / "layered-frame.sh").read_bytes()), "executables")
    expected = [*MAG.values(), *LIB.values(), *(FRAME + mode for mode in MODES)]
    require(sorted(pilot[6:-1]) == sorted(name + ": test" for name in expected), "harness inventory")
    for group, (exe, cases) in GROUPS.items():
        for label, name in cases.items():
            task = f"oc3-{group}{REV[:7]}-{label}.1"
            output = checked(rows[label], task, binary[exe])
            require("test " + name + " ... ok" in output
                    and any(line.startswith("test result: ok. 1 passed; 0 failed;") for line in output), task)
    return binary


def main():
    if len(sys.argv) == 2:
        base = Path(sys.argv[1])
        rows = {"build": record(base, "lfrpre" + REV[:7], "build")}
        for group, (_, cases) in GROUPS.items():
            rows.update({label: record(base, group + REV[:7], label) for label in cases})
        verify(rows)
        with TARGET.open("x") as f:
            json.dump(rows, f, indent=2)
            f.write("\n")
    verify(json.loads(TARGET.read_bytes()))
    print("The layered frame preflight and all 12 individual controls passed.")


if __name__ == "__main__":
    main()
