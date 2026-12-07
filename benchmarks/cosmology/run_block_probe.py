"""Measure local stepping against a finer shared clock at fixed force resolution."""

import csv
from itertools import groupby
import math
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

import numpy as np

from run_adaptive_interval import pin, read, require, save
from run_box128_log16 import SNAPSHOT_HEADER, load_particles


def verify_block_clock(path, plan, selected):
    rows = []
    start = plan["initial"]["scale_factor"]
    end = plan["scale_factor_end"]
    previous = start
    with path.open(newline="") as stream:
        for step, (label, group) in enumerate(groupby(csv.DictReader(stream), lambda row: row["step"]), 1):
            bins = list(group)
            a, b = (float(bins[0][name]) for name in ("scale_start", "scale_end"))
            populations = [int(row["particles"]) for row in bins]
            impulses = [int(row["pair_kicks"]) for row in bins]
            evaluations = 2 if step == 1 else 1
            require(int(label) == step and a == previous and a < b <= end
                    and math.log(b / a) <= selected["cap"] + 1e-14, "registered synchronized interval")
            require([int(row["bin"]) for row in bins] == list(range(len(bins)))
                    and len(bins) - 1 <= plan["maximum_bin"]
                    and sum(populations) == plan["initial"]["particles"] and populations[-1] > 0
                    and min(populations + impulses) >= 0, "complete particle and kick inventory")
            require(all(float(row["scale_start"]) == a and float(row["scale_end"]) == b
                        and int(row["mesh_evaluations"]) == evaluations
                        and int(row["finest_intervals"]) == 2**(len(bins) - 1)
                        for row in bins), "common bin interval and PM clock")
            rows.append(dict(start=a, end=b, counts=populations, kicks=impulses, mesh=evaluations))
            previous = b
    require(len(rows) == selected["steps"] and previous == end, "closed bin schedule")
    return rows


def run_case(plan, label):
    selected = plan["selections"][label]
    initial = plan["initial"]
    threads = plan["resources"]["threads"]
    require(int(os.environ["SLURM_CPUS_PER_TASK"]) == threads, "registered CPU allocation")
    executable = Path("cosmology-box").resolve()
    require(pin(executable) == plan["binary"] and pin(Path("start.csv")) == initial["raw"],
            "identical verified binary and movie restart")
    folder = Path(label)
    folder.mkdir()
    target = folder / "end.txt"
    target.write_text(repr(plan["scale_factor_end"]) + "\n")
    native = folder / "output"
    argv = [str(executable), "--threads", str(threads), "--gaussian-split-tsc", str(plan["softening"])]
    if label != "uniform":
        argv.extend(("--block-step", str(plan["eta"]), str(plan["maximum_bin"])))
    argv.extend(map(str, ["start.csv", initial["box_length"], plan["mesh"], plan["omega_m"],
                          plan["hubble_today"], plan["gravitational_constant"], initial["scale_factor"],
                          selected["cap"], target, native]))
    runtime = dict(job_id=os.environ["SLURM_JOB_ID"], argv=argv, plan=pin(Path("plan.json")),
                   start=initial["raw"], binary=plan["binary"], selection=label)
    save(folder / "intent.json", runtime)
    started = time.monotonic()
    log = folder / "native.log"
    with log.open("xb") as stream:
        result = subprocess.run(argv, stdout=stream, stderr=subprocess.STDOUT, check=False)
    save(folder / "command.json", dict(runtime, returncode=result.returncode, log=pin(log),
                                      elapsed_seconds=time.monotonic() - started,
                                      peak_rss_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss))
    require(result.returncode == 0, "successful native evolution")
    index = native / "snapshots.csv"
    with index.open(newline="") as stream:
        first, last = csv.DictReader(stream)
    require(int(first["snapshot"]) == 0 and int(last["snapshot"]) == 1
            and int(first["step"]) == 0 and int(last["step"]) == selected["steps"]
            and float(first["scale_factor"]) == initial["scale_factor"]
            and float(last["scale_factor"]) == plan["scale_factor_end"]
            and pin(native / "particles-0000.csv") == initial["raw"], "same restart and exact endpoint")
    clock = native / "block_timesteps.csv"
    schedule = None if label == "uniform" else verify_block_clock(clock, plan, selected)
    save(folder / "verified.json", dict(runtime, steps=selected["steps"], clock=schedule,
                                       clock_file=None if schedule is None else pin(clock),
                                       endpoint=pin(native / "particles-0001.csv"), index=pin(index),
                                       command=pin(folder / "command.json")))


def compare(candidate, reference, length, softening):
    left = np.stack([candidate[axis] for axis in "xyz"])
    right = np.stack([reference[axis] for axis in "xyz"])
    delta = left - right
    delta -= length * np.rint(delta / length)
    dx2 = np.sum(delta**2, axis=0)
    dv2 = np.zeros(len(candidate))
    speed2 = np.zeros(len(candidate))
    for axis in "xyz":
        dv2 += (candidate["v" + axis] - reference["v" + axis])**2
        speed2 += reference["v" + axis]**2
    require(speed2.sum() > 0.0, "nonzero reference peculiar velocities")
    return dict(position_rms_over_softening=float(np.sqrt(dx2.mean()) / softening),
                position_max_over_softening=float(np.sqrt(dx2.max()) / softening),
                relative_velocity_rms=float(np.sqrt(dv2.sum() / speed2.sum())),
                max_velocity_error=float(np.sqrt(dv2.max())))


def review(plan):
    datasets, records = {}, {}
    source = Path("start.csv")
    initial = plan["initial"]
    require(pin(source) == initial["raw"], "original verified L50 restart")
    start = load_particles(source, SNAPSHOT_HEADER, columns=(0, 1))
    require(len(start) == initial["particles"] and np.all(start["id"][1:] > start["id"][:-1])
            and np.isfinite(start["mass"]).all() and (start["mass"] > 0.0).all(), "original particle inventory")
    length, end = initial["box_length"], plan["scale_factor_end"]
    for label in plan["selections"]:
        folder = Path(label)
        row = read(folder / "verified.json")
        endpoint = folder / "output/particles-0001.csv"
        require(row["selection"] == label and row["plan"] == pin(Path("plan.json"))
                and row["binary"] == plan["binary"] and row["start"] == initial["raw"]
                and row["endpoint"] == pin(endpoint)
                and row["steps"] == plan["selections"][label]["steps"]
                and row["command"] == pin(folder / "command.json"), "registered complete endpoint")
        candidate = load_particles(endpoint, SNAPSHOT_HEADER)
        require(np.array_equal(candidate["id"], start["id"])
                and np.array_equal(candidate["mass"], start["mass"]), "same particle IDs and masses")
        for axis in "xyz":
            require(np.all((candidate[axis] >= 0.0) & (candidate[axis] < length))
                    and np.isfinite(candidate["v" + axis]).all()
                    and np.array_equal(candidate["q" + axis] / end, candidate["v" + axis]),
                    "periodic positions and synchronized momenta")
        datasets[label], records[label] = candidate, row
    require(len({row["job_id"] for row in records.values()}) == len(records), "independent case jobs")
    metrics = {label: compare(datasets[label], datasets["uniform"], length, plan["softening"])
               for label in ("block", "block-half")}
    coarse, fine = metrics["block"], metrics["block-half"]
    mixed = {label: all(sum(count > 0 for count in row["counts"]) > 1 for row in records[label]["clock"])
             for label in metrics}
    within_limits = all(fine[key] <= limit for key, limit in plan["comparison_limits"].items())
    improvements = {key: fine[key] <= coarse[key] for key in plan["comparison_limits"]}
    passed = all(mixed.values()) and within_limits and all(improvements.values())
    save(Path("comparison.json"), dict(plan=pin(Path("plan.json")), cases=records, metrics=metrics,
                                      adaptive_intervals_mixed=mixed, fine_meets_rms_limits=within_limits,
                                      finer_cap_reduces_rms=improvements, passed=passed, full_box_qualified=False,
                                      review_job=os.environ["SLURM_JOB_ID"]))
    return passed


if __name__ == "__main__":
    registered = read(Path("plan.json"))
    require(registered["schema"] == "openmhd-c1-box128-block-probe-v1", "registered 128 cubed probe")
    selection = sys.argv[1]
    if selection == "review":
        sys.exit(0 if review(registered) else 1)
    run_case(registered, selection)
