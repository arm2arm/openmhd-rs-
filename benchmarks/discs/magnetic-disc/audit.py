#!/usr/bin/env python3
"""Check all archived solver receipts, including the rejected discretisations."""
import hashlib
import json
from pathlib import Path
import re

from check import LINEAR, PILOTS, growth, pilots, require, saturation

ROOT = Path(__file__).parent / "rows"
CONTROLS = ["cooling", "moving", "oblique", "rollback", "pressure"]
VERSIONS = {
    "v1": ("a3f9cf51", "41a4584c"),
    "v2": ("21f6e72d", "21f6e72d"),
    "v3": ("c2658bf0", None),
    "v4": ("8f65acc3", "8f65acc3"),
    "v5": ("27344827", "27344827"),
    "v6": ("be1451ec", "be1451ec"),
    "v7": ("22cb6fc6", "22cb6fc6"),
    "reference": ("2ba5de8c", "2ba5de8c"),
}


# These are measurements of the archived histories. Only check.py defines the limits.
VERDICTS = {"v4": False, "v5": False, "v6": False, "v7": False, "reference": False}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_continuation(pilot, extension):
    restart = pilot["checkpoint_sha256"]
    require(re.fullmatch(r"[a-f0-9]{64}", restart) and restart == extension["input_sha256"],
            "wrong input checkpoint")
    require(re.fullmatch(r"[a-f0-9]{64}", extension["checkpoint_sha256"]),
            "missing final checkpoint")
    require(pilot["end_utc"] <= extension["start_utc"] <= extension["end_utc"],
            "extension precedes checkpoint")
    require(pilot["cpus"] == extension["cpus"] and pilot["solver_sha256"] == extension["solver_sha256"],
            "changed solver or worker count at restart")


def check_mpi(text):
    lines = text.splitlines()
    require(len(lines) == 13 and lines[-1] == "COMPLETE", "missing MPI records")
    require(re.fullmatch(r"[a-f0-9]{64}  disc-mpi", lines[0]), "invalid binary fingerprint")
    for start, end in [(1, 2), (3, 2), (5, 1), (7, 2)]:
        require(re.fullmatch(fr"STATE {4*end} {160*end} [a-f0-9]{{64}}", lines[start])
                and lines[start+1] == f"COMPLETE {end} {160*end}", "bad MPI state")
    require(lines[1] == lines[3] == lines[7], "layout-dependent MPI state")
    digest = lines[9].split()[0]
    require(re.fullmatch(r"[a-f0-9]{64}", digest) and
            lines[9:12] == [digest+"  "+f+".bin" for f in ("single", "double", "resumed")],
            "unequal MPI checkpoint files")


def audit(root, name):
    folder = root / name
    m = json.loads((folder / "manifest.json").read_text())
    gate, driver = VERSIONS[name]
    require(m["gate_revision"].startswith(gate), "incorrect preflight revision")
    expected = {"controls/" + c + ".txt" for c in CONTROLS[:4 if name == "v1" else 5]}
    if name in ("v5", "v6", "v7", "reference"):
        expected.update(["controls/history.txt", "controls/filter.txt"])
    if name in ("v6", "v7", "reference"):
        expected.add("controls/wall.txt")
    if name in ("v7", "reference"):
        expected.update(["controls/tangential.txt", "controls/upwind.txt"])
    failed = {"controls/moving.txt"} if name == "v3" else set()
    if driver:
        require(m["driver_revision"].startswith(driver), "incorrect driver revision")
        expected.update(f"linear/{c}{n}.txt" for c, n in LINEAR)
        for case, n, seed in PILOTS:
            key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}.txt"
            expected.add("pilots/" + key)
            if name in VERDICTS:
                expected.add("extensions/" + key)
                check_continuation(m["records"]["pilots/" + key], m["records"]["extensions/" + key])
            if name in ("v1", "v2") and case == "turbulent":
                failed.add("pilots/" + key)
        require(sha(folder / "mpi.txt") == m["mpi_sha256"], "MPI file changed")
        check_mpi((folder / "mpi.txt").read_text())
    require(set(m["records"]) == expected, "missing or extra executions")
    binaries = {}
    for key, record in m["records"].items():
        path = folder / key
        require(sha(path) == record["rows_sha256"], "rows changed " + key)
        control = key.startswith("controls/")
        binary = record["solver_sha256"]
        require(re.fullmatch(r"[0-9a-f]{64}", binary) and
                binaries.setdefault(control, binary) == binary, "changed build")
        require((record["status"] != 0) == (key in failed), "unexpected exit status")
        if control:
            outcome = "FAILED. 0 passed; 1 failed" if key in failed else "ok. 1 passed; 0 failed"
            require("test result: " + outcome in path.read_text(), "test result missing")
    if driver:
        require(growth(folder / "linear"), "growth regression")
        successful = pilots(folder / "pilots")
        require(set(successful) == ({"h12s11"} if failed else {"h12s11", "m12s11", "m12s29",
                                                             "m16s11", "m16s29"}),
                "wrong pilot outcomes")
        if name in VERDICTS:
            require(saturation(folder / "extensions", successful) == VERDICTS[name],
                    "recorded saturation verdict changed")
    print(f"{name} verified {len(expected)} executions, including {len(failed)} failures")


if __name__ == "__main__":
    for version in VERSIONS:
        audit(ROOT, version)
