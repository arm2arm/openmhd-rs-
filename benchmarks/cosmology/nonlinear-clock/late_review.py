"""Measure the late clock trajectories from retained native REANA outputs."""
import argparse
import csv
import hashlib
import itertools
import math
import json
from pathlib import Path

import numpy as np

from late_case import CASES, END, SOURCE, arguments, digest
from late_packets import receipts
from structure import PROTOCOL, fof_labels, membership
from replay_gravity_time_bins import PLAN, compare, read_particles, require
from replay_matched_boxes import BOX64, BOX64_PROTOCOL, git_blob
from review_matched_box import compare_power, fourier, independent_modes

WINDOW = dict(start=1.0, end=END, particles=64**3, length_mpc_over_h=100.)


def clock_history(path, cap, steps, cached):
    """The current TreePM constructor caches its first PM field. Buckets do not."""
    history, previous = [], WINDOW["start"]
    with path.open(newline="") as stream:
        groups = itertools.groupby(csv.DictReader(stream), lambda row: int(row["step"]))
        for step, (index, group) in enumerate(groups, 1):
            rows = list(group)
            end = float(rows[0]["scale_end"])
            counts = [int(r["particles"]) for r in rows]
            kicks = [int(r["pair_kicks"]) for r in rows]
            mesh = 2 if step == 1 and not cached else 1
            require(index == step and previous < end <= END
                    and math.log(end / previous) <= cap + 1e-14, "PM step")
            require(1 <= len(rows) <= 13 and min(counts + kicks) >= 0 and counts[-1] > 0
                    and sum(counts) == WINDOW["particles"], "bin inventory")
            require(all(int(r["bin"]) == i and int(r["mesh_evaluations"]) == mesh
                        and int(r["finest_intervals"]) == 2**(len(rows) - 1)
                        and float(r["scale_start"]) == previous and float(r["scale_end"]) == end
                        for i, r in enumerate(rows)), "dyadic clock or PM work")
            history.append(dict(start=previous, end=end, particles=counts, pair_kicks=kicks, mesh=mesh))
            previous = end
    require(len(history) == steps and previous == END, "incomplete clock")
    return history


def read_case(folder, key, initial):
    cap, steps, eta, theta = CASES[key]
    folder = folder / key
    record = json.loads((folder / "receipt.json").read_bytes())
    files = {"particles-0001.csv", "configuration.txt", "snapshots.csv"}
    if eta is not None:
        files.add("block_timesteps.csv")
    require(record == receipts()[key] and record["case"] == key and record["command"] == arguments(key)
            and record["initial"] == SOURCE and set(record["files"]) == files
            and all(digest(folder / f) == record["files"][f] for f in files), "wrong case or output")
    config = dict(line.split("=", 1) for line in (folder / "configuration.txt").read_text().splitlines())
    model = "gaussian-split" if theta is None else "treepm-quadrupole"
    require(config.pop("model") == f"flat-lambda-cdm-{model}-tsc-v1", "force model")
    want = dict(softening_comoving=0.01, box_length=100., mesh_side=512, particles=64**3,
                omega_m=0.308, hubble_today=100., g=43.0187083681447, max_log_step=cap)
    if eta is not None:
        require(config.pop("timestep") == "gaussian-split-adaptive-block-v1", "step choice")
        want.update(acceleration_step_eta=eta, maximum_bin=12)
    if theta is not None:
        want["opening_theta"] = theta
    require({k: float(v) for k, v in config.items()} == want, "unexpected solver configuration")
    with (folder / "snapshots.csv").open() as stream:
        first, last = csv.DictReader(stream)
    for row, i, a, step in [(first, 0, 1., 0), (last, 1, END, steps)]:
        require(int(row["snapshot"]) == i and int(row["step"]) == step
                and float(row["scale_factor"]) == a, "wrong clock endpoint")
    points = read_particles(folder / "particles-0001.csv", WINDOW, END)
    require(all(np.array_equal(initial[k], points[k]) for k in ("id", "mass")), "changed catalogue")
    if eta is not None:
        history = clock_history(folder / "block_timesteps.csv", cap, steps, theta is not None)
        record["history"] = history
        record["mixed"] = all(sum(n > 0 for n in step["particles"]) > 1 for step in history)
    return points, record


def protocol():
    source = git_blob(f"{BOX64}/{BOX64_PROTOCOL}")
    require(hashlib.sha256(source).hexdigest() == PROTOCOL, "changed power and group protocol")
    return json.loads(source)


def extract(points, dest, record):
    """Measure direct mass-weighted modes and periodic groups for one snapshot."""
    plan = protocol()
    x = np.column_stack([points[k] for k in "xyz"])
    bins = independent_modes(plan["power"]["mode_edges"])
    labels = fof_labels(x, points["mass"], points["id"], 100.,
                        plan["haloes"]["linking_length_over_spacing"])
    spectrum = fourier(x, points["mass"], 100., np.concatenate(bins))
    require(np.isfinite(spectrum).all(), "nonfinite mode")
    with dest.open("xb") as stream:
        np.savez(stream, labels=labels, spectrum=spectrum,
                 endpoint=record["files"]["particles-0001.csv"], protocol=PROTOCOL)


def structure(folder, key, record, reference, plan):
    with np.load(folder / f"{key}.npz", allow_pickle=False) as data:
        require(str(data["endpoint"]) == record["files"]["particles-0001.csv"]
                and str(data["protocol"]) == PROTOCOL, "wrong endpoint or protocol")
        spectrum, labels = data["spectrum"], data["labels"]
    if reference is None:
        reference = spectrum, labels
    power = plan["power"]
    edges, index, entries = power["mode_edges"], 0, []
    for low, high, group in zip(edges, edges[1:], independent_modes(edges)):
        part = slice(index, index + len(group))
        row = compare_power(spectrum[part], reference[0][part], 100., 100.**3 / WINDOW["particles"],
                            power, power["comparisons"]["rust_time"])
        row.update(low=low, high=high, signed=row["candidate_power"]/row["reference_power"] - 1)
        entries.append(row)
        index += len(group)
    require(index == len(spectrum) == len(reference[0]) and len(labels) == WINDOW["particles"],
            "incomplete power or group inventory")
    record["bands"] = entries
    record["groups"] = membership(labels, reference[1], plan["haloes"]["count_edges"])
    return reference


def review(folder, initial):
    def momentum(data):
        return np.array([data["mass"] @ data["q"+k] for k in "xyz"])

    limits = json.loads(PLAN.read_bytes())["limits"]
    plan = protocol()
    norm = np.sum(initial["mass"] * np.sqrt(sum(initial["q"+k]**2 for k in "xyz")))
    require(norm > 0 and np.all(initial["mass"] == initial["mass"][0]), "invalid masses or norm")
    cases, data, reference = {}, {}, None
    for key in CASES:
        points, row = read_case(folder, key, initial)
        reference = structure(folder, key, row, reference, plan)
        row["momentum_error"] = float(np.linalg.norm(momentum(points) - momentum(initial)) / norm)
        cases[key], data[key] = row, points
    require(len({row["binary"] for row in cases.values()}) == 1, "different executable")
    checks = {}
    for key, row in cases.items():
        row["comparison"] = {name: compare(data[key], data[name], 100., 0.01)
                             for name in ("reference", "refined", "bucket")}
        checks[key + "_momentum"] = row["momentum_error"] < 1e-10
        if key != "coarse":
            checks[key + "_power"] = all(b["passed"] for b in row["bands"])
        if "history" in row:
            checks[key + "_mixed"] = row["mixed"]
            for field, limit in limits.items():
                checks[key + "_" + field] = row["comparison"]["reference"][field] <= limit
    opened = cases["opened"]["comparison"]["bucket"]
    # The cache changes the PM work count, not the physical time bins.
    # clock_history checks the PM refresh count independently for each solver.
    def clock(key):
        return [(r["start"], r["end"], r["particles"], r["pair_kicks"])
                for r in cases[key]["history"]]

    checks["open_tree_clock"] = clock("opened") == clock("bucket")
    checks["open_tree_position"] = opened["position_rms_over_softening"] < 1e-6
    checks["open_tree_velocity"] = opened["relative_velocity_rms"] < 1e-10
    groups = cases["reference"]["groups"]
    require(groups["added_pairs"] == groups["lost_pairs"] == 0
            and all(r["signed"] == 0 for r in cases["reference"]["bands"]), "self comparison")
    return dict(schema="openmhd-c1-late-v1", protocol=PROTOCOL, window=WINDOW, limits=limits,
                cases=cases, checks=checks, passed=all(checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--extract", choices=CASES)
    args = parser.parse_args()
    require(digest(args.initial) == SOURCE, "wrong starting snapshot")
    initial = read_particles(args.initial, WINDOW, 1.)
    if args.extract:
        key = args.extract
        points, record = read_case(args.folder, key, initial)
        extract(points, args.folder / f"{key}.npz", record)
    else:
        results = review(args.folder, initial)
        print(json.dumps(results, indent=2, allow_nan=False, sort_keys=True))
        raise SystemExit(int(not results["passed"]))
