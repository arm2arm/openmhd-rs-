"""Reproduce the measured MPI command-line comparisons without a simulation."""

import json

import case
from audit import audit, compare_tables, evidence, require


def compare():
    files, _ = evidence(case, "25cc67c7", "drv30")
    report = {}
    histories = {}
    for key, data in files.items():
        active = key not in ("gas1", "gas2")
        result, *tables = audit(data, int(key[-1]), 4096 if active else 64,
                                1.e-12, 0.01, float(case.inputs(key)[3]), sink=active, dense=True)
        require(result["steps"] == (1 if key in ("seed2", "gas2") else 2), "step count")
        require(result["stars"] == result["steps"] * (4096 if active else 64), "dense births")
        report[key], histories[key] = result, tables
    for new, old in (("resume3", "seed2"), ("gas1", "gas2")):
        for extended, prior in zip(histories[new], histories[old], strict=True):
            require(extended[:len(prior)] == prior, "history changed across restart")
    a, b = histories["direct3"], histories["resume3"]
    require(report["direct3"]["hashes"] == report["resume3"]["hashes"], "different physical records")
    require(a[1:] == b[1:], "hole or birth data changed")
    result = {
        "cases": report,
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
