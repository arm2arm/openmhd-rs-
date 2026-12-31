"""Reproduce the measured MPI command-line comparisons without a simulation."""

import json

from pathlib import Path
import re
import sys

import case
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "source-driver-mpi"))
from audit import audit, compare_tables, evidence, require


def clock(entry, steps, cells=4096):
    records = re.findall(
        r"particle-blocks step=(\d+) a=(\S+) dark=(\[.*?\]) stars=(\[.*?\]) "
        r"hole=(None|Some\(\d+\)) kicks=(\[.*?\]) drifts=(\d+)", entry["progress"])
    require([int(r[0]) for r in records] == steps, "missing particle diagnostics")
    output = []
    for step, a, dm, stars, bh, kicks, drifts in records:
        i = int(step)
        dark, stars, kicks = map(json.loads, (dm, stars, kicks))
        hole = None if bh == "None" else int(bh[5:-1])
        require(float(a) == (0.0101 if i == 1 else 0.010101), "epoch")
        require(len(stars) == len(dark) == len(kicks) and int(drifts) == 1 << (len(dark)-1),
                "clock size")
        require(sum(dark) == cells and sum(stars) == (i-1)*cells, "opening count")
        require(hole is None if i == 1 else hole is not None and 0 <= hole < len(dark), "sink bin")
        output.append(dict(step=i, dark=dark, stars=stars, sink=hole, kicks=kicks, drifts=int(drifts)))
    return output


def compare():
    files, receipts = evidence(case, "c4876f9e", "jdrv30")
    clocks = clock(receipts["direct3"], [1, 2])
    require(clocks == clock(receipts["seed2"], [1]) + clock(receipts["resume3"], [2]), "restart clock")
    report = {}
    histories = {}
    for key, data in files.items():
        result, *tables = audit(data, int(key[-1]), 4096,
                                1.e-12, 0.01, float(case.inputs(key)[3]),
                                sink=True, dense=True, particle_eta=float(case.ETA))
        require(result["steps"] == (1 if key == "seed2" else 2), "step count")
        require(result["stars"] == result["steps"] * 4096, "dense births")
        report[key], histories[key] = result, tables
    for extended, prior in zip(histories["resume3"], histories["seed2"], strict=True):
        require(extended[:len(prior)] == prior, "history changed across restart")
    a, b = histories["direct3"], histories["resume3"]
    require(report["direct3"]["hashes"] == report["resume3"]["hashes"], "different physical records")
    require(a[1:] == b[1:], "hole or birth data changed")
    result = {
        "cases": report,
        "clocks": clocks,
        "max_relative_source_difference": compare_tables(a[0], b[0]),
        "identical_hole_and_birth_tables": a[1:] == b[1:],
        "identical_restart_bytes": files["direct3"]["restart.bin"] == files["resume3"]["restart.bin"],
        "accreted_msun_per_h": a[1][-1]["accreted"] * 1.e10,
        "heat_box_units": a[1][-1]["heat"],
        "host_stars_at_activation": a[1][0]["host_stars"],
        "refused": sorted(case.CASES - case.WRITES),
    }
    return result


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
