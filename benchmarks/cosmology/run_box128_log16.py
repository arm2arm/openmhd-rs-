"""Evolve the C1 L50 box and verify all sixteen synchronized snapshots."""

import csv
import fcntl
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np

from gadget_snapshot import import_snapshot
from run_adaptive_interval import pin, read, require, save


START_HEADER = "id,mass,x,y,z,vx,vy,vz"
SNAPSHOT_HEADER = START_HEADER + ",qx,qy,qz"


def load_particles(path, header, columns=None):
    names = header.split(",")
    if columns is not None:
        names = [names[i] for i in columns]
    datatype = [(name, "u8" if name == "id" else "f8") for name in names]
    with path.open(encoding="ascii") as stream:
        require(stream.readline().strip() == header, f"particle schema in {path.name}")
        return np.loadtxt(stream, delimiter=",", dtype=datatype, usecols=columns, ndmin=1)


def project(particles, length, side):
    x, y = [particles[axis] * (side / length) for axis in ("x", "y")]
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    fx, fy = x - i, y - j
    mass = particles["mass"]
    projected = np.zeros(side * side, dtype=np.float64)
    for dx, wx in ((0, 1 - fx), (1, fx)):
        for dy, wy in ((0, 1 - fy), (1, fy)):
            cells = ((j + dy) % side) * side + (i + dx) % side
            projected += np.bincount(cells, mass * wx * wy, minlength=side * side)
    require(math.isclose(projected.sum(), mass.sum(), rel_tol=2e-14), "projected mass closure")
    return projected.reshape(side, side) / projected.mean()


def capture_initial(run, plan, job):
    native = run / "reference/snapshot_ics_000.hdf5"
    initial = run / "initial"
    expected = plan["initial"]
    if not initial.exists():
        temporary = run / f".initial-{job}"
        temporary.mkdir()
        raw, receipt = import_snapshot(
            [native], commit=plan["gadget"]["commit"], expected_count=expected["particles"],
            expected_scale_factor=expected["scale_factor"],
        )
        (temporary / "particles.csv").write_bytes(raw)
        save(temporary / "snapshot.json", receipt)
        temporary.rename(initial)
    receipt = read(initial / "snapshot.json")
    header = receipt["header"]
    require(
        receipt["gadget_commit"] == plan["gadget"]["commit"]
        and receipt["particles"] == expected["particles"]
        and all(header[field] == expected[field] for field in expected if field != "particles")
        and header["units"] == plan["units"]
        and receipt["source_shards"] == {native.name: dict(pin(native), particles=expected["particles"])}
        and pin(initial / "particles.csv") == receipt["output"],
        "pinned native dark-matter catalogue and GADGET-4 units",
    )
    return initial / "particles.csv", receipt


def publish_snapshot(run, ordinal, path, scale, steps, initial, job, provenance):
    data = load_particles(path, SNAPSHOT_HEADER)
    length = provenance["box_length"]
    require(
        np.array_equal(data["id"], initial["id"]) and np.array_equal(data["mass"], initial["mass"]),
        "exact initial IDs and masses at each epoch",
    )
    for axis in ("x", "y", "z"):
        require(np.all((data[axis] >= 0.0) & (data[axis] < length)), "periodic positions")
        require(np.isfinite(data["v" + axis]).all() and np.isfinite(data["q" + axis]).all()
                and np.array_equal(data["q" + axis] / scale, data["v" + axis]),
                "finite peculiar velocities and synchronized canonical momenta")
    if ordinal == 0:
        require(all(np.array_equal(initial[name], data[name]) for name in initial.dtype.names),
                "GADGET-4 handoff reproduces every initial particle value")
    temp = run / "snapshots" / f".{ordinal:02}-{job}"
    temp.mkdir()
    density = project(data, length, provenance["projection_side"])
    np.save(temp / "density.npy", density, allow_pickle=False)
    # Native CSVs are closed by the child process. Copy from node scratch.
    shutil.copyfile(path, temp / "particles.csv")
    record = dict(provenance, index=ordinal, a=scale, z=1.0 / scale - 1.0, steps=steps,
                  job=job, count=len(data), total_mass=float(data["mass"].sum()),
                  raw=pin(temp / "particles.csv"), projection=pin(temp / "density.npy"))
    save(temp / "receipt.json", record)
    temp.rename(run / "snapshots" / f"{ordinal:02}")
    print(f"Snapshot {ordinal + 1:02}/16  a={scale:.8f}  z={record['z']:.5f}  step={steps}", flush=True)


def completed(run, ordinal, scale, provenance):
    folder = run / "snapshots" / f"{ordinal:02}"
    receipt = read(folder / "receipt.json")
    require(
        receipt["index"] == ordinal and receipt["a"] == scale and receipt["z"] == 1.0 / scale - 1.0
        and all(receipt[key] == value for key, value in provenance.items())
        and pin(folder / "particles.csv") == receipt["raw"]
        and pin(folder / "density.npy") == receipt["projection"],
        "verified checkpoint from this exact campaign",
    )
    return receipt


def run_evolution(run):
    job = os.environ["SLURM_JOB_ID"]
    threads = int(os.environ["SLURM_CPUS_PER_TASK"])
    plan = read(run / "plan.json")
    evolution = plan["evolution"]
    scales = evolution["scale_factors"]
    native = run / "cosmology-box"
    require(plan["schema"] == "openmhd-c1-box128-log16-v1"
            and len(scales) == 16 and scales[0] == plan["initial"]["scale_factor"] and scales[-1] == 1.0
            and all(a < b and math.isclose(math.log(b / a), math.log(64) / 15, abs_tol=4e-15, rel_tol=0.0)
                    for a, b in zip(scales, scales[1:]))
            and threads == evolution["threads"] and pin(native) == evolution["binary"],
            "registered parallel solver and logarithmic epochs")
    input_path, imported = capture_initial(run, plan, job)
    initial = load_particles(input_path, START_HEADER)
    require(len(initial) == plan["initial"]["particles"] and np.all(initial["id"][1:] > initial["id"][:-1]),
            "complete sorted initial particle inventory")
    provenance = dict(plan=pin(run / "plan.json"), binary=pin(native), input=imported["output"],
                      box_length=imported["header"]["box_length"], projection_side=plan["projection"]["grid"],
                      threads=threads, scheme=evolution["scheme"])
    (run / "snapshots").mkdir(exist_ok=True)
    steps = 0
    prior = None
    for ordinal, (start, end) in enumerate(zip(scales, scales[1:]), 1):
        if (run / "snapshots" / f"{ordinal:02}").is_dir():
            earlier = completed(run, ordinal - 1, start, provenance) if prior is None else prior
            prior = completed(run, ordinal, end, provenance)
            require(prior["steps"] > earlier["steps"], "increasing checkpoint clock")
            steps = prior["steps"]
            input_path = run / "snapshots" / f"{ordinal:02}" / "particles.csv"
            continue
        with tempfile.TemporaryDirectory(prefix="c1-box128-", dir=os.environ.get("SLURM_TMPDIR")) as scratch:
            work = Path(scratch)
            epochs = work / "epochs.txt"
            epochs.write_text(f"{end!r}\n")
            output = work / "output"
            header = imported["header"]
            argv = [str(native), "--threads", str(threads), str(input_path), str(header["box_length"]),
                    str(evolution["force_mesh"]), str(header["omega_m"]), str(header["hubble_today"]),
                    str(header["gravitational_constant"]), repr(start), str(evolution["max_log_step"]),
                    str(epochs), str(output)]
            print(f"Starting interval {ordinal:02}/15  a={start:.8f} → {end:.8f}", flush=True)
            started = time.monotonic()
            subprocess.run(argv, check=True)
            with (output / "snapshots.csv").open(newline="") as stream:
                first, final = csv.DictReader(stream)
            advance = int(final["step"])
            require(first["snapshot"] == "0" and final["snapshot"] == "1"
                    and int(first["step"]) == 0 and float(first["scale_factor"]) == start
                    and float(final["scale_factor"]) == end
                    and advance == math.ceil(math.log(end / start) / evolution["max_log_step"]),
                    "native boundary landing and expected synchronized step count")
            native_start = output / "particles-0000.csv"
            if ordinal == 1 and not (run / "snapshots/00").exists():
                publish_snapshot(run, 0, native_start, start, 0, initial, job, provenance)
            if prior is None:
                prior = completed(run, ordinal - 1, start, provenance)
            require(pin(native_start) == prior["raw"], "byte-identical synchronized restart")
            steps += advance
            print(f"Interval {ordinal:02} evolved in {time.monotonic() - started:.1f} s", flush=True)
            publish_snapshot(run, ordinal, output / "particles-0001.csv", end, steps, initial, job, provenance)
            input_path = run / "snapshots" / f"{ordinal:02}" / "particles.csv"
            prior = completed(run, ordinal, end, provenance)

    frames = [read(run / "snapshots" / f"{index:02}" / "receipt.json") for index in range(len(scales))]
    save(run / "result.json", dict(provenance, total_steps=steps, snapshots=frames, initial_snapshot=imported,
                                  execution_job=job, c1_comparison_qualified=False))


if __name__ == "__main__":
    root = Path(sys.argv[1]).resolve()
    with (root / "evolve.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run_evolution(root)
