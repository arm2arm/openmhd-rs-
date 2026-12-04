"""Check the native C1 start against the independently written HDF5 state."""

import csv
import gzip
import io
import json
import math
from pathlib import Path
import subprocess
import sys
import time

import h5py
import numpy as np

from c1_gadget_build import pin, verify_inputs


COLUMNS = ("id", "mass", "x", "y", "z", "vx", "vy", "vz", "qx", "qy", "qz")


def read_particles(path):
    with path.open(newline="") as stream:
        rows = csv.reader(stream)
        if tuple(next(rows)) != COLUMNS:
            raise ValueError("unexpected C1 particle columns")
        ids, data = [], []
        for row in rows:
            ids.append(int(row[0]))
            data.append(tuple(map(float, row[1:])))
    return np.array(ids, dtype=np.uint64), np.asarray(data, dtype=np.float64)


def compare(raw, start, end, count=32**3):
    with h5py.File(io.BytesIO(raw), "r") as native:
        box = native["Header"].attrs["BoxSize"]
        a = native["Header"].attrs["Time"]
        particles = native["PartType1"]
        ids = particles["ParticleIDs"][...]
        order = np.argsort(ids)
        positions = particles["Coordinates"][...]
        positions[positions == box] = 0.0
        peculiar = math.sqrt(a) * particles["Velocities"][...]
        mass = native["Header"].attrs["MassTable"][1]
        masses = np.full((len(ids), 1), mass) if mass else particles["Masses"][...][:, None]
        expected = np.concatenate((masses, positions, peculiar, a * peculiar), axis=1)[order]
    initial_ids, initial = read_particles(start)
    end_ids, final = read_particles(end)
    if len(ids) != count or (len(np.unique(ids)) != len(ids)) or not np.array_equal(initial_ids, ids[order]):
        raise ValueError("wrong initial GADGET-4 ID inventory")
    if not np.array_equal(initial, expected):
        raise ValueError("Rust initial state differs from the native HDF5 particle values")
    if (not np.array_equal(end_ids, initial_ids) or not np.array_equal(final[:, 0], initial[:, 0])
            or not np.isfinite(final).all() or np.any(final[:, 1:4] < 0.0) or np.any(final[:, 1:4] >= box)):
        raise ValueError("invalid evolved C1 particle inventory or state")
    displacement = final[:, 1:4] - initial[:, 1:4]
    displacement -= box * np.rint(displacement / box)
    largest = float(np.max(np.linalg.norm(displacement, axis=1)))
    if largest == 0.0:
        raise ValueError("the matched box did not evolve")
    return dict(particles=len(ids), exact_initial_values=True, largest_displacement=largest, box_length=float(box))


def run(inputs):
    plan = json.loads((inputs / "handoff-input.json").read_bytes())
    verify_inputs(inputs, plan)
    source = json.loads((inputs / "initial.json").read_bytes())
    metadata = source["import"]
    native = gzip.decompress((inputs / "initial.hdf5.gz").read_bytes())
    csv_body = gzip.decompress((inputs / "particles.csv.gz").read_bytes())
    program = gzip.decompress((inputs / "cosmology-box.gz").read_bytes())
    count = plan.get("particles", 32**3)
    selection = plan.get("selection", dict(side=32, cpus=2))
    switches = []
    if "force_profile" in selection:
        profile = selection["force_profile"]
        if profile["name"] != "gaussian-split-tsc-v1":
            raise ValueError("different registered handoff force profile")
        switches = ["--gaussian-split-tsc", str(profile["softening_comoving_mpc_over_h"])]
    if (pin(csv_body) != metadata["output"] or pin(program) != plan["binary"]
            or {**pin(native), "particles": count} != metadata["source_shards"]["snapshot_ics_000.hdf5"]):
        raise ValueError("wrong native HDF5, converted CSV, or C1 executable")
    for path, body in (("cosmology-box", program), ("initial.csv", csv_body), ("epochs.txt", b"0.015869140625\n")):
        with Path(path).open("xb") as stream:
            stream.write(body)
    Path("cosmology-box").chmod(0o755)
    header = metadata["header"]
    command = ["./cosmology-box", "--threads", str(selection["cpus"]), *switches,
               "initial.csv", str(header["box_length"]), str(selection["side"]),
               *(str(header[k]) for k in ("omega_m", "hubble_today", "gravitational_constant", "scale_factor")),
               "0.02", "epochs.txt", "rust"]
    started = time.monotonic()
    with Path("driver.log").open("xb") as stream:
        child = subprocess.run(command, stdout=stream, stderr=subprocess.STDOUT)
    seconds = time.monotonic() - started
    if child.returncode:
        raise ValueError(f"matched C1 run returned {child.returncode}")
    root = Path("rust")
    with (root / "snapshots.csv").open(newline="") as stream:
        epoch = [(int(r["snapshot"]), float(r["scale_factor"]), int(r["step"])) for r in csv.DictReader(stream)]
    if epoch != [(0, 0.015625, 0), (1, 0.015869140625, 1)]:
        raise ValueError("expected one synchronized step at the registered scale factors")
    check = compare(native, root / "particles-0000.csv", root / "particles-0001.csv", count)
    outputs = {}
    for name in ("configuration.txt", "snapshots.csv", "particles-0000.csv", "particles-0001.csv"):
        data = (root / name).read_bytes()
        body = gzip.compress(data, compresslevel=6, mtime=0) if name.startswith("particles-") else data
        exported = name + ".gz" if name.startswith("particles-") else name
        with Path(exported).open("xb") as stream:
            stream.write(body)
        outputs[exported] = pin(body)
    report = dict(input=plan, argv=command, checks=check, epochs=epoch, outputs=outputs)
    if "selection" in plan:
        report["driver_seconds"] = seconds
    return report


if __name__ == "__main__":
    result = run(Path(sys.argv[1]).resolve())
    with Path("handoff.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
