"""Audit both 16-block quarter-box runs and the one-block PM grid comparison."""
from hashlib import sha256
import argparse
import json
import math
from pathlib import Path

from live_checkpoint import inspect_state
import verify_density
from verify_owners import require

# Executable fingerprints embedded by the native writer, distinct builds.
PLAIN = "e2dff51c083cfa132c953546ec475f8c8d0fa301758b40aa4f918df906c33f3b"
LIVE = "e8ac28bec5b2108830d20691bb7e72978ce5ed6a8ecbf048eb7315edfc5bcb3e"
THREADS = {"pilot": 1, "pilot-mpi": 2, "pilot-fine": 3, "plain": 1,
           "coarse-1": 1, "coarse-4": 4, "refined-1": 1, "refined-4": 4,
           "prefix": 3, "serial": 4, "fine": 4, "direct": 2, "duo": 2, "restart": 2}


def fit_records(lines, grid, blocks):
    require(len(lines) == len(blocks), "fit count")
    measures = []
    for i, (row, block) in enumerate(zip(lines, blocks)):
        tag, number, side, count, *rest = row.split()
        require(tag == "FIT" and int(number) == i and int(side) == grid, "fit identity")
        iterations = int(count)
        residual, force, gas, dm = map(float, rest)
        require(0 <= residual <= 1e-12 and 0 <= force <= 1e-10
                and 0 < gas < math.inf and 0 < dm < math.inf, "fit measurements")
        if block["action"] == "Keep":
            require(iterations == 0 and residual == 0, "spurious re-fit")
        else:
            require(0 < iterations <= 2048, "missing or incomplete fit")
        require(abs(block["edit_energy"]) < 1e-12, "energy jump")
        measures.append(dict(iterations=iterations, residual=residual, force=force,
                             gas_rms=gas, dm_rms=dm))
    return measures


def trajectory(path, live, driver=None):
    report = verify_density.inspect(path, duo=True, fitted=live)
    require(all(report["pending_coverage"].values()), "missing pending transfers")
    runs = report["histories"]
    if live:
        for name, rows in report.pop("fits").items():
            runs[name]["fits"] = fit_records(rows, 8, runs[name]["blocks"])
    for run in runs.values():
        blocks = run["blocks"]
        whole = (blocks[-1]["mechanical"][2]-blocks[0]["mechanical"][0]
                 + (blocks[-1]["potential"][2]-blocks[0]["potential"][0]))
        require(abs(whole - run["sum_evolution"] - run["sum_edit"]) <= 1e-13,
                "energy partition")
    states = {}
    for name in report["checkpoints"]:
        reference = runs["fine" if "fine" in name else "serial"]
        stop = (1 if name.startswith("pilot") else 8 if name == "prefix" else 16)
        raw = (path/name/"result").read_bytes()
        states[name] = inspect_state(raw, 8 if live else 0, live or driver is not None,
                                     "fine" in name, reference["blocks"][:stop],
                                     driver or (LIVE if live else PLAIN))
        if name in report["segments"]:
            last = report["segments"][name]["windows"][-1]
            require(last["due"][1] == states[name]["fast"], "cap census")
    report["states"] = states
    return report


def pilot(folder, name, grid, driver):
    job, label, nodes, ranks = (folder/"job").read_text().split()
    require(job.isdigit() and label == name and nodes == ranks == "1"
            and not (folder/"err").read_bytes(), "PM pilot job")
    rows = (folder/"log").read_text().splitlines()
    require(len(rows) == (2 if grid else 1), "PM pilot rows")
    blocks = verify_density.history(rows[-1:], pilot=True)["blocks"]
    raw = (folder/"result").read_bytes()
    state = inspect_state(raw, grid, True, False, blocks, driver)
    measurements = fit_records(rows[:1], grid, blocks)[0] if grid else {}
    return dict(checkpoint=sha256(raw).hexdigest(), state=state,
                block=blocks[0], **measurements)


def pilots(raw, live, driver=LIVE):
    sizes = {}
    for name, side in (("plain", 0), ("coarse-1", 4), ("pilot", 8), ("refined-1", 16)):
        record = pilot(live/name, name, side, driver)
        if side in (4, 16):
            other = name.replace("-1", "-4")
            require(record == pilot(live/other, other, side, driver), "worker comparison")
            for filename in ("log", "result"):
                require((live/name/filename).read_bytes() == (live/other/filename).read_bytes(),
                        "worker bytes")
        sizes[str(side)] = record
    require((raw/"pilot/log").read_bytes() == (live/"plain/log").read_bytes(),
            "uncorrected quarter-box control changed")
    for record in sizes.values():
        block = record["block"]
        require(all(block[key] == sizes["0"]["block"][key]
                    for key in ("target", "site", "cells", "min_mass", "max_mass")),
                "unmatched merger")
    return sizes


def inspect(root, driver=None):
    raw, live = root/"plain", root/"live"
    cases = {"plain": trajectory(raw, False, driver), "live": trajectory(live, True, driver)}
    jobs = {}
    for group, path in (("plain", raw), ("live", live)):
        names = cases[group]["checkpoints"] if group == "plain" else THREADS
        for name in names:
            job = (path/name/"job").read_text().split()[0]
            require(job not in jobs, "duplicate Slurm job")
            jobs[job] = [group, name]
            if group == "live":
                require(int((path/name/"threads").read_text()) == THREADS[name], "thread count")
    for case in cases.values():
        for key in ("serial", "fine"):
            for a, b in zip(cases["plain"]["histories"]["serial"]["blocks"],
                            case["histories"][key]["blocks"]):
                require(all(a[k] == b[k] for k in ("action", "target", "site", "cells")),
                        "unmatched cell edits")
    return dict(trajectories=cases, grids=pilots(raw, live, driver or LIVE), jobs=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--driver", type=Path, help="Local executable used for both new runs")
    args = parser.parse_args()
    fingerprint = sha256(args.driver.read_bytes()).hexdigest() if args.driver else None
    print(json.dumps(inspect(args.root, fingerprint), indent=2, allow_nan=False))
