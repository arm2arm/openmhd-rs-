"""Read one stitched C03 projected-profile run directory.

A run directory holds ``case.json`` (the stitched case), ``initial.txt`` (the
native initial export), ``stitched.txt`` (the joined native trace) and
``stitched.json`` (the stitcher's report with its physical review). The
readers here only authenticate those files against the report and parse the
cells; the physical verdicts stay with the stitcher.
"""

import hashlib
import json
import math
from pathlib import Path

from review_initial import number, require


PROJECTED = "projected-initial-v1"


def sha256_file(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for body in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(body)
            size += len(body)
    return size, digest.hexdigest()


def load_run(folder):
    """Authenticate one run directory and return its case and stitch report."""
    folder = Path(folder)
    case = json.loads((folder / "case.json").read_bytes())
    report = json.loads((folder / "stitched.json").read_bytes())
    require(case.get("profile") == PROJECTED and report.get("schema") == "openmhd-c03-stitched-cartesian-v1"
            and report["case"] == case and "physical" in report, "a reviewed projected-profile C03 run")
    size, digest = sha256_file(folder / "stitched.txt")
    require((size, digest) == (report["bytes"], report["sha256"]), "stitched trace bytes of the report")
    pin = report["physical"]["initial"]
    size, digest = sha256_file(folder / "initial.txt")
    require((size, digest) == (pin["bytes"], pin["sha256"]), "initial export bytes of the report")
    require(report["final_time"] == case["end"] and report["accepted_steps"] > 0, "a run that reached its end")
    frozen_row(case)
    return case, report


def frozen_row(case):
    """The single freeze_v1.json row this case runs, with its frozen threads, cap and endpoint."""
    from run_c03_case import FREEZE, driver_fixture, driver_motion

    rows = [row for row in json.loads(FREEZE.read_bytes())["matrix"]
            if (driver_fixture(row), row["n"], driver_motion(row)) == (case["fixture"], case["n"], case["motion"])]
    require(len(rows) == 1 and rows[0]["threads"] == case["threads"] and rows[0]["cap_count"] == case["cap_count"]
            and float(rows[0]["end_time"]) == case["end"] and case["audit"] is False,
            "the case is a frozen C03 matrix row")
    return rows[0]


def initial_cells(folder, n):
    """Owner -> initial record (position, winding, offset, volume, conserved, B, density, pressure)."""
    cells = {}
    with (Path(folder) / "initial.txt").open("rb") as stream:
        header = stream.readline().split()
        require(header[:1] == [b"openmhd-c03-projected-initial-v1"] and int(header[2]) == n,
                "projected initial export")
        require(stream.readline().startswith(b"MODEL ") and stream.readline().startswith(b"FRAME "),
                "projected model and frame rows")
        for _ in range(n**3):
            words = stream.readline().split()
            require(len(words) == 20 and words[0] == b"CELL", "complete projected initial cell")
            owner = words[1].decode("ascii")
            values = list(map(number, words[2:]))
            require(owner not in cells, "unique initial owner")
            cells[owner] = dict(position=values[0:3], winding=(0, 0, 0), offset=None, volume=values[3],
                                conserved=values[4:9], magnetic=values[13:16], density=values[16],
                                pressure=values[17])
        require(stream.readline().split() == [b"END", str(n**3).encode()] and not stream.readline(),
                "closed projected initial export")
    return cells


def final_cells(folder, n):
    """Owner -> final snapshot record, plus the snapshot time."""
    cells, time = {}, None
    with (Path(folder) / "stitched.txt").open("rb") as stream:
        for line in stream:
            if line.startswith(b"C03_SNAPSHOT "):
                require(time is None, "one endpoint snapshot")
                header = line.split()
                require(len(header) == 5 and int(header[2]) == n**3, "complete endpoint snapshot header")
                time = number(header[4])
                continue
            if time is None or not line.startswith(b"CELL "):
                continue
            words = line.split()
            require(len(words) == 29, "complete endpoint cell")
            owner = words[1].decode("ascii")
            values = list(map(number, words[5:]))
            require(owner not in cells, "unique endpoint owner")
            cells[owner] = dict(position=values[0:3], winding=tuple(map(int, words[2:5])), offset=values[3:6],
                                volume=values[6], conserved=values[7:12], magnetic=values[16:19],
                                density=values[19], pressure=values[20], divergence=values[21:24])
    require(time is not None and len(cells) == n**3, "complete endpoint owner inventory")
    return cells, time


def canonical_index(owner, n):
    require(len(owner) == 32 and owner[:16] == f"{303:016x}", "registered C03 owner namespace")
    index = int(owner[16:], 16)
    require(0 <= index < n**3, "registered C03 owner ordinal")
    return index


def finite(values):
    return all(math.isfinite(v) for v in values)
