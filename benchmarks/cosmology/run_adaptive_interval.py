"""Run one pinned Newton interval and verify its physical clock and restart."""

import argparse
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    return json.loads(path.read_bytes())


def pin(path):
    sha = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(block)
            size += len(block)
    return {"bytes": size, "sha256": sha.hexdigest()}


def save(path, data):
    temp = path.with_suffix(".json.partial")
    with temp.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
    os.link(temp, path)
    temp.unlink()


def verify_clock(path, plan, eta, start, end, steps):
    matter = plan["omega_m"]
    dark_energy = 1.0 - matter
    h0 = plan["hubble_today"]

    def time_at(a):
        if dark_energy == 0.0:
            return 2.0 * a**1.5 / (3.0 * h0)
        return (2.0 * math.asinh(math.sqrt(dark_energy / matter) * a**1.5)
                / (3.0 * h0 * math.sqrt(dark_energy)))

    previous = start
    smallest, largest, peak_time_fraction = math.inf, 0.0, 0.0
    step = limited = 0
    with path.open(newline="") as stream:
        rows = csv.DictReader(stream)
        require(rows.fieldnames == ["step", "scale_start", "scale_ceiling", "scale_end",
                                    "maximum_force_norm"], "adaptive clock columns")
        for step, row in enumerate(rows, 1):
            a, ceiling, b, force = (float(row[key]) for key in rows.fieldnames[1:])
            require(int(row["step"]) == step and a == previous and a < b <= ceiling <= end
                    and math.isfinite(force) and force >= 0.0, "ordered finite adaptive clock")
            upper = math.log(a) + plan["max_log_step"]
            expected = end if upper >= math.log(end) else min(end, math.exp(upper))
            require(abs(ceiling - expected) <= 8 * math.ulp(ceiling), "log cap and epoch ceiling")
            if force:
                allowed = math.sqrt(2.0 * eta * plan["softening_comoving_mpc_over_h"] * a**3 / force)
                elapsed = time_at(b) - time_at(a)
                require(elapsed <= allowed + 16 * math.ulp(time_at(b)), "proper-time acceleration cap")
                h = h0 * math.sqrt(matter / ceiling**3 + dark_energy)
                selected = min(ceiling, math.exp(math.log(a) + h * allowed))
                require(abs(b - selected) <= 8 * math.ulp(ceiling), "selected adaptive endpoint")
                peak_time_fraction = max(peak_time_fraction, elapsed / allowed)
            else:
                require(b == ceiling, "zero-force ceiling")
            interval = math.log(b / a)
            smallest, largest = min(interval, smallest), max(interval, largest)
            previous = b
            limited += int(b < ceiling)
    require(steps > 0 and step == steps and previous == end, "complete adaptive clock")
    return dict(steps=steps, force_limited_steps=limited, min_log_step=smallest,
                max_log_step=largest, peak_proper_time_fraction=peak_time_fraction)


def parent_input(run, plan, protocol, selection, epoch, parent_job):
    if epoch == 1:
        require(parent_job == "initial", "registered common initial state")
        return run / "particles.csv.gz", protocol["initial_csv_sha256"], protocol["rust_initial_output_sha256"]
    folder = run / selection / str(epoch - 1)
    parent = read(folder / "receipt.json")
    require(parent["job_id"] == parent_job and parent["selection"] == selection
            and parent["epoch"] == epoch - 1
            and parent["scale_end"] == plan["scale_factors"][epoch - 2]
            and parent["plan"] == pin(run / "plan.json")
            and parent["binary"] == plan["binary"], "same successful previous interval")
    snapshot = folder / "endpoint.csv.gz"
    require(pin(snapshot) == parent["snapshot_gzip"], "parent compressed snapshot")
    sha = parent["snapshot"]["sha256"]
    return snapshot, sha, sha


def run_interval(run, selection, epoch, parent_job, scratch):
    plan_path = run / "plan.json"
    protocol_path = run / "original-protocol.json"
    plan = read(plan_path)
    protocol = read(protocol_path)
    require(plan["schema"] == "openmhd-c1-box64-adaptive-match-v1"
            and pin(protocol_path) == plan["original_protocol"], "registered adaptive match")
    for key in ("box_length_mpc_over_h", "initial_scale_factor", "particles", "scale_factors"):
        require(protocol[key] == plan[key], "common matched-box " + key)
    require(protocol["force_profile"]["name"] == plan["force_profile"] == "gaussian-split-tsc-v1"
            and protocol["force_profile"]["softening_comoving_mpc_over_h"]
            == plan["softening_comoving_mpc_over_h"], "unchanged reference force profile")
    program = run / "cosmology-box"
    require(pin(program) == plan["binary"] and (run / "revision").read_text().strip() == plan["native_source"],
            "same executable as the adaptive clock comparison")
    choices = plan["selections"][selection]
    threads = choices["threads"]
    require(int(os.environ["SLURM_CPUS_PER_TASK"]) == threads, "registered CPU declaration")
    require(1 <= epoch <= len(plan["scale_factors"]), "registered epoch ordinal")
    start = ([plan["initial_scale_factor"]] + plan["scale_factors"])[epoch - 1]
    end = plan["scale_factors"][epoch - 1]
    origin, input_sha, start_sha = parent_input(run, plan, protocol, selection, epoch, parent_job)
    folder = run / selection / str(epoch)
    folder.mkdir(parents=True)
    job = dict(job_id=os.environ["SLURM_JOB_ID"], parent_job=parent_job, selection=selection,
               epoch=epoch, scale_start=start, scale_end=end, parameters=choices,
               plan=pin(plan_path), protocol=pin(protocol_path), binary=pin(program), runner=pin(Path(__file__)))

    with tempfile.TemporaryDirectory(prefix="openmhd-c1-", dir=scratch) as name:
        work = Path(name)
        input_path = work / "start.csv"
        with gzip.open(origin, "rb") as raw, input_path.open("xb") as output:
            shutil.copyfileobj(raw, output)
        require(pin(input_path)["sha256"] == input_sha, "original synchronized input state")
        (work / "end.txt").write_text(f"{end!r}\n")
        arguments = ["--threads", threads, "--gaussian-split-tsc", plan["softening_comoving_mpc_over_h"],
                     "--acceleration-step", choices["eta"], "start.csv", plan["box_length_mpc_over_h"],
                     choices["mesh"], plan["omega_m"], plan["hubble_today"], plan["gravitational_constant"],
                     start, plan["max_log_step"], "end.txt", "output"]
        argv = [str(program), *map(str, arguments)]
        save(folder / "intent.json", dict(job, arguments=argv[1:], start=pin(input_path)))
        started = time.monotonic()
        log_path = folder / "process.log"
        with log_path.open("xb") as log:
            child = subprocess.run(argv, cwd=work, stdout=log, stderr=subprocess.STDOUT)
        elapsed = time.monotonic() - started
        command = dict(returncode=child.returncode, seconds=elapsed, log=pin(log_path))
        save(folder / "command.json", command)
        require(child.returncode == 0, "native cosmology exit status")
        require(pin(program) == job["binary"] and pin(plan_path) == job["plan"], "settled execution pins")
        output = work / "output"
        with (output / "snapshots.csv").open(newline="") as stream:
            initial, final = csv.DictReader(stream)
        require(int(initial["step"]) == 0 and float(initial["scale_factor"]) == start
                and float(final["scale_factor"]) == end, "exact start and target scale factors")
        require(pin(output / "particles-0000.csv")["sha256"] == start_sha, "byte-identical native start")
        clock = verify_clock(output / "timesteps.csv", plan, choices["eta"], start, end, int(final["step"]))
        for item in ("configuration.txt", "snapshots.csv", "timesteps.csv"):
            with (output / item).open("rb") as raw, (folder / item).open("xb") as retained:
                shutil.copyfileobj(raw, retained)
        snapshot = output / "particles-0001.csv"
        compressed = folder / "endpoint.csv.gz"
        with snapshot.open("rb") as raw, compressed.open("xb") as retained:
            with gzip.GzipFile(filename="", fileobj=retained, mode="wb", mtime=0, compresslevel=1) as archive:
                shutil.copyfileobj(raw, archive)
        save(folder / "receipt.json", dict(job, command=command, clock=clock, start_sha256=start_sha,
                                           snapshot=pin(snapshot), snapshot_gzip=pin(compressed)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("selection")
    parser.add_argument("epoch", type=int)
    parser.add_argument("parent_job")
    parser.add_argument("--scratch", type=Path, required=True)
    args = parser.parse_args()
    run_interval(args.run.resolve(), args.selection, args.epoch, args.parent_job, args.scratch)
