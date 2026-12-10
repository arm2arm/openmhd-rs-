"""Replay one registered gravity window locally and measure its endpoint error."""

import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import platform
import subprocess
import time

import numpy as np


PLAN = Path(__file__).with_name("gravity_time_bins_validation.json")
PARTICLE_COLUMNS = "id,mass,x,y,z,vx,vy,vz,qx,qy,qz".split(",")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def pin(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
            size += len(block)
    return {"bytes": size, "sha256": digest.hexdigest()}


def save(path, data):
    temporary = path.with_suffix(".partial")
    with temporary.open("x") as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    temporary.rename(path)


def read_particles(path, window, scale_factor):
    dtype = [(name, "u8" if name == "id" else "f8") for name in PARTICLE_COLUMNS]
    with path.open(encoding="ascii") as stream:
        require(stream.readline().strip().split(",") == PARTICLE_COLUMNS, "synchronized CSV schema")
        data = np.loadtxt(stream, delimiter=",", dtype=dtype, ndmin=1)
    require(len(data) == window["particles"] and np.all(data["id"][1:] > data["id"][:-1])
            and np.isfinite(data["mass"]).all() and (data["mass"] > 0.0).all(), "ordered IDs and valid masses")
    for axis in "xyz":
        position = data[axis]
        velocity = data["v" + axis]
        require(np.all((position >= 0.0) & (position < window["length_mpc_over_h"]))
                and np.isfinite(velocity).all() and np.array_equal(data["q" + axis] / scale_factor, velocity),
                "periodic positions and synchronized canonical momentum")
    return data


def read_bins(path, window, selection, maximum_bin):
    previous = window["start"]
    history = []
    with path.open(newline="") as stream:
        rows = csv.DictReader(stream)
        for step, (key, group) in enumerate(itertools.groupby(rows, lambda row: row["step"]), 1):
            bins = list(group)
            a, b = (float(bins[0][field]) for field in ("scale_start", "scale_end"))
            counts = [int(row["particles"]) for row in bins]
            kicks = [int(row["pair_kicks"]) for row in bins]
            mesh = 2 if step == 1 else 1
            require(int(key) == step and a == previous and a < b <= window["end"]
                    and math.log(b / a) <= selection["cap"] + 1e-14, "registered PM interval")
            require([int(row["bin"]) for row in bins] == list(range(len(bins)))
                    and len(bins) - 1 <= maximum_bin and counts[-1] > 0
                    and sum(counts) == window["particles"] and min(counts + kicks) >= 0,
                    "complete time-bin inventory")
            require(all(float(row["scale_start"]) == a and float(row["scale_end"]) == b
                        and int(row["mesh_evaluations"]) == mesh
                        and int(row["finest_intervals"]) == 2**(len(bins) - 1) for row in bins),
                    "shared dyadic endpoint and PM refresh count")
            history.append({"start": a, "end": b, "particles": counts, "pair_kicks": kicks, "mesh": mesh})
            previous = b
    require(len(history) == selection["steps"] and previous == window["end"], "complete block schedule")
    return history


def run_selection(plan, window, label, binary, initial, output):
    selection = window["selections"][label]
    force, background, adaptive = (plan[key] for key in ("force", "background", "adaptive"))
    softening = force["softening_comoving_mpc_over_h"]
    directory = output / label
    directory.mkdir()
    epoch = directory / "epoch.txt"
    epoch.write_text(f"{window['end']!r}\n")
    args = ["--threads", window["threads"], "--gaussian-split-tsc", softening]
    if label != "shared":
        args += ["--block-step", adaptive["eta"], adaptive["maximum_bin"]]
    args += [initial, window["length_mpc_over_h"], force["mesh"], background["omega_m"],
             background["hubble_today"], background["gravitational_constant"], window["start"],
             selection["cap"], epoch, directory / "native"]
    print(f"Starting {label} with {selection['steps']} mesh intervals", flush=True)
    started = time.monotonic()
    with (directory / "native.log").open("xb") as log:
        proc = subprocess.run([str(binary), *map(str, args)], stdout=log, stderr=subprocess.STDOUT, check=False)
    elapsed = time.monotonic() - started
    save(directory / "command.json", {"returncode": proc.returncode, "wall_seconds": elapsed})
    require(proc.returncode == 0, f"{label} exited with status {proc.returncode}")

    native = directory / "native"
    endpoint = native / "particles-0001.csv"
    index = native / "snapshots.csv"
    with index.open(newline="") as stream:
        first, last = csv.DictReader(stream)
    require(first["snapshot"] == "0" and last["snapshot"] == "1"
            and int(first["step"]) == 0 and int(last["step"]) == selection["steps"]
            and float(first["scale_factor"]) == window["start"] and float(last["scale_factor"]) == window["end"]
            and pin(native / "particles-0000.csv") == window["input"], "identical start and synchronized endpoint")
    clock = native / "block_timesteps.csv"
    if label == "shared":
        require(not clock.exists(), "shared-clock result has no block log")
        history = None
    else:
        history = read_bins(clock, window, selection, adaptive["maximum_bin"])
    receipt = {"wall_seconds": elapsed, "steps": selection["steps"], "endpoint": pin(endpoint),
               "snapshots": pin(index), "configuration": pin(native / "configuration.txt"),
               "block_clock": None if history is None else pin(clock), "history": history}
    print(f"Finished {label} in {elapsed:.1f} s", flush=True)
    return endpoint, receipt


def compare(candidate, reference, length, softening):
    dx2 = np.zeros(len(candidate))
    dv2 = np.zeros(len(candidate))
    v2 = np.zeros(len(candidate))
    for axis in "xyz":
        displacement = candidate[axis] - reference[axis]
        displacement -= length * np.rint(displacement / length)
        dx2 += displacement**2
        dv2 += (candidate["v" + axis] - reference["v" + axis])**2
        v2 += reference["v" + axis]**2
    require(v2.sum() > 0.0, "nonzero reference peculiar velocities")
    return {"position_rms_over_softening": float(np.sqrt(dx2.mean()) / softening),
            "relative_velocity_rms": float(np.sqrt(dv2.sum() / v2.sum())),
            "position_max_over_softening": float(np.sqrt(dx2.max()) / softening),
            "velocity_max": float(np.sqrt(dv2.max()))}


def run_label(label, binary, source, output):
    plan_pin = pin(PLAN)
    plan = json.loads(PLAN.read_bytes())
    require(plan["schema"] == "openmhd-gravity-time-bins-validation-v1", "registered replay")
    window = plan["windows"][label]
    binary_pin = pin(binary)
    require(pin(source) == window["input"], "pinned original snapshot")
    start = read_particles(source, window, window["start"])
    output.mkdir()

    data, records = {}, {}
    for selection in ("shared", "block", "block_half"):
        endpoint, records[selection] = run_selection(plan, window, selection, binary, source, output)
        data[selection] = read_particles(endpoint, window, window["end"])
        require(np.array_equal(data[selection]["id"], start["id"])
                and np.array_equal(data[selection]["mass"], start["mass"]), "identical IDs and masses")
    require(pin(binary) == binary_pin and pin(PLAN) == plan_pin and pin(source) == window["input"],
            "stable executable, input and registered thresholds")

    metrics = {name: compare(data[name], data["shared"], window["length_mpc_over_h"],
                             plan["force"]["softening_comoving_mpc_over_h"])
               for name in ("block", "block_half")}
    coarse, fine = metrics["block"], metrics["block_half"]
    mixed = {name: all(sum(n > 0 for n in entry["particles"]) > 1 for entry in records[name]["history"])
             for name in metrics}
    passed = all(mixed.values()) and all(fine[key] <= bound and fine[key] < coarse[key]
                                         for key, bound in plan["limits"].items())
    save(output / "comparison.json", {"schema": "openmhd-gravity-time-bins-replay-v1", "label": label,
                                      "binary": binary_pin, "input": window["input"], "plan": plan_pin,
                                      "platform": platform.platform(), "numpy": np.__version__,
                                      "limits": plan["limits"], "metrics": metrics, "cases": records,
                                      "mixed_bins": mixed, "passed": passed})
    print(json.dumps({"window": label, "passed": passed, "metrics": metrics}, sort_keys=True), flush=True)
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", choices=("box64", "box128"))
    parser.add_argument("binary", type=Path)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if run_label(args.label, args.binary.resolve(), args.input, args.output) else 1)
