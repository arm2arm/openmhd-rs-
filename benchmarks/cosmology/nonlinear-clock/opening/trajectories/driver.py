"""One matched opening-angle trajectory on a shared logarithmic clock."""
import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1]
if (BASE / "adaptive_run.py").is_file():
    sys.path[:0] = [str(BASE), str(BASE / "softening")]
import adaptive_run as early
import softening_case as late

ANGLES = {"t000": "0", "t015": "0.15", "t030": "0.30", "t050": "0.50", "t070": "0.70"}
CLOCKS = {1: "0.0025", 62: "0.000078125", 123: "0.0000390625"}
FILES = ("configuration.txt", "snapshots.csv", "particles-0001.csv")
SOURCES = ("driver.py", "adaptive_run.py", "softening_case.py")
CASES = {f"{tag}-s{count}": (theta, count) for tag, theta in ANGLES.items() for count in CLOCKS}
CASES["direct-s1"] = (None, 1)
require = early.require


def stage(key):
    return "early" if CASES[key][1] == 1 else "late"


def setup(key):
    """Return starting epoch, last epoch, input and synchronized initial digests."""
    if stage(key) == "early":
        return str(early.START), early.EARLY[0], early.SOURCE, early.INITIAL
    return "1", 1.0048, late.SOURCE, late.SOURCE


def arguments(key):
    theta, count = CASES[key]
    force = (["--gaussian-split-tsc", "0.01"] if theta is None else
             ["--treepm-quadrupole", "0.01", theta, "--tree-lanes", "1"])
    return ["./solver", "--threads", "8", *force, "initial.csv", "100", "512", "0.308",
            "100", "43.0187083681447", setup(key)[0], CLOCKS[count], "epochs", "native"]


def verify(key, configuration, snapshots):
    theta, count = CASES[key]
    start, end, _, _ = setup(key)
    expected = dict(softening_comoving=0.01, max_log_step=float(CLOCKS[count]), mesh_side=512,
                    box_length=100, particles=64**3, omega_m=0.308, hubble_today=100, g=43.0187083681447)
    model = "flat-lambda-cdm-gaussian-split-tsc-v1"
    if theta is not None:
        model = "flat-lambda-cdm-treepm-quadrupole-tsc-v1"
        expected.update(opening_theta=float(theta), tree_lanes=1)
    pairs = [line.split("=", 1) for line in configuration.splitlines()]
    require(len(pairs) == len(expected)+1 and all(len(row) == 2 for row in pairs), "field count")
    fields = dict(pairs)
    require(fields.pop("model", None) == model and
            {k: float(v) for k, v in fields.items()} == expected, "wrong force or clock")
    rows = list(csv.reader(snapshots.splitlines()))
    require(len(rows) == 3 and rows[0] == ["snapshot", "scale_factor", "redshift", "step"], "epochs")
    for row, i, a, steps in zip(rows[1:], (0, 1), (float(start), end), (0, count)):
        require(len(row) == 4 and int(row[0]) == i and float(row[1]) == a and int(row[3]) == steps
                and abs(float(row[2])-(1/a-1)) < 1e-14, "output scale or step")


def identity(key):
    _, _, initial, snapshot = setup(key)
    return dict(case=key, stage=stage(key), revision=late.REVISION, command=arguments(key),
                initial=initial, synchronized=snapshot, binary=late.BINARY)


def receipt(key, row):
    files = row.get("files", {})
    require(set(files) == set(FILES) and row == dict(identity(key), files=files, packet=row.get("packet")),
            "trajectory identity")
    for value in [row.get("packet"), *files.values()]:
        require(isinstance(value, str) and len(value) == 64
                and all(c in "0123456789abcdef" for c in value), "digest")
    return row


def run(key):
    native = Path("native")
    row = identity(key)
    require(early.digest(Path("initial.csv")) == row["initial"], "wrong input")
    require(early.SOLVER == early.digest(Path("solver")) == row["binary"], "wrong executable")
    Path("epochs").write_text(f"{setup(key)[1]}\n")
    subprocess.run(row["command"], check=True, timeout=900 if stage(key) == "early" else 7200)
    require(early.digest(native / "particles-0000.csv") == row["synchronized"], "initial state")
    verify(key, (native/FILES[0]).read_text(), (native/FILES[1]).read_text())
    packet = Path("endpoint.tar.gz")
    with tarfile.open(packet, "x:gz", compresslevel=2) as archive:
        for name in FILES:
            archive.add(native/name, arcname=name)
    row.update(packet=early.digest(packet), files={name: early.digest(native/name) for name in FILES})
    print(json.dumps(receipt(key, row), sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key", choices=CASES)
    run(parser.parse_args().key)
