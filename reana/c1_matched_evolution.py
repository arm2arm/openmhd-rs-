"""One immutable C1 matched-box evolution with original particle outputs."""

import csv
import gzip
import io
import json
import math
from pathlib import Path
import subprocess
import sys

import h5py
import numpy as np

from c1_gadget_build import pin, runtime, verify_inputs
from c1_gadget_handoff import read_particles
from gadget_snapshot import DM_TYPE, field, member, snapshot_header


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def read_common(inputs, protocol):
    report = json.loads((inputs / "initial.json").read_bytes())["import"]
    csv_body = gzip.decompress((inputs / "particles.csv.gz").read_bytes())
    if pin(csv_body) != report["output"] or report["output"]["sha256"] != protocol["initial_csv_sha256"]:
        raise ValueError("different C1 initial particle data")
    rows = csv.reader(io.StringIO(csv_body.decode("ascii")))
    if next(rows) != ["id", "mass", "x", "y", "z", "vx", "vy", "vz"]:
        raise ValueError("unexpected initial particle columns")
    ids, masses = zip(*((int(row[0]), float(row[1])) for row in rows))
    ids = np.asarray(ids, dtype=np.uint64)
    masses = np.asarray(masses, dtype=np.float64)
    header = report["header"]
    if (len(ids) != protocol["particles"] or len(ids) != len(np.unique(ids))
            or header["scale_factor"] != protocol["initial_scale_factor"]
            or header["box_length"] != protocol["box_length_mpc_over_h"]):
        raise ValueError("different C1 initial inventory or header")
    return csv_body, header, ids, masses


def verify_particles(ids, masses, positions, initial_ids, initial_masses, box):
    order = np.argsort(ids)
    if (not np.array_equal(ids[order], initial_ids) or not np.array_equal(masses[order], initial_masses)
            or positions.shape != (len(ids), 3) or not np.isfinite(positions).all()
            or np.any(positions < 0.0) or np.any(positions >= box)):
        raise ValueError("evolved particles differ in identity, mass or periodic coordinate bounds")


def publish_snapshot(index, filename, format_name, scale_factor):
    raw = filename.read_bytes()
    packed = gzip.compress(raw, compresslevel=5, mtime=0)
    output = f"snapshot-{index:02}.gz"
    write(Path(output), packed)
    return dict(name=output, native_name=filename.name, format=format_name, scale_factor=scale_factor,
                raw=pin(raw), compressed=pin(packed))


def execute(command, workspace, env=None):
    with Path("native.log").open("xb") as stream:
        child = subprocess.run(command, cwd=workspace, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if child.returncode != 0:
        raise RuntimeError(f"native program returned {child.returncode}")
    return dict(argv=command, returncode=child.returncode, log=pin(Path("native.log").read_bytes()))


def run_rust(workspace, inputs, csv_body, header, ids, masses, protocol, selection, selected_binary):
    program = gzip.decompress((inputs / "cosmology-box.gz").read_bytes())
    if pin(program) != selected_binary:
        raise ValueError("wrong C1 particle-mesh executable")
    write(workspace / "cosmology-box", program)
    (workspace / "cosmology-box").chmod(0o755)
    write(workspace / "initial.csv", csv_body)
    epochs = "".join(f"{a:.17g}\n" for a in protocol["scale_factors"])
    write(Path("epochs.txt"), epochs.encode("ascii"))
    profile = selection.get("force_profile")
    switches = []
    if profile is not None:
        flag = {"gaussian-split-v1": "--gaussian-split", "gaussian-split-tsc-v1": "--gaussian-split-tsc"}.get(profile["name"])
        if profile != protocol["force_profile"] or flag is None:
            raise ValueError("different registered cosmology force profile")
        switches = [flag, str(profile["softening_comoving_mpc_over_h"])]
    command = ["./cosmology-box", "--threads", str(selection["cpus"]), *switches, "initial.csv", str(header["box_length"]),
               str(selection["mesh"]), *(str(header[k]) for k in (
                   "omega_m", "hubble_today", "gravitational_constant", "scale_factor"
               )), str(selection["max_log_step"]), str(Path("epochs.txt").resolve()), "output"]
    recorded = execute(command, workspace)
    output = workspace / "output"
    first = output / "particles-0000.csv"
    if pin(first.read_bytes())["sha256"] != protocol["rust_initial_output_sha256"]:
        raise ValueError("Rust solver did not start from the verified particle state")
    with (output / "snapshots.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    steps = [int(row["step"]) for row in rows]
    actual = [float(row["scale_factor"]) for row in rows]
    if (actual != [protocol["initial_scale_factor"], *protocol["scale_factors"]] or steps[0] != 0
            or any(a >= b for a, b in zip(steps, steps[1:]))):
        raise ValueError("unexpected Rust native snapshot clock")
    snapshots = []
    for index, a in enumerate(actual[1:], 1):
        file = output / f"particles-{index:04}.csv"
        output_ids, particles = read_particles(file)
        verify_particles(output_ids, particles[:, 0], particles[:, 1:4], ids, masses, header["box_length"])
        snapshots.append(publish_snapshot(index, file, "openmhd-c1-particle-csv", a))
    write(Path("resolved-parameters.txt"), (output / "configuration.txt").read_bytes())
    return recorded, snapshots, steps


def gadget_parameters(inputs, selection, name="gadget_c1_box32.txt"):
    if Path(name).name != name:
        raise ValueError("GADGET-4 parameter input must be a staged file name")
    replacements = {**selection["parameters"], "TimeLimitCPU": selection["seconds"] - 120}
    revised = []
    for line in (inputs / name).read_text().splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("%"):
            key = stripped.split()[0]
            if key in replacements:
                line = f"{key} {replacements.pop(key)}"
        revised.append(line)
    if replacements:
        raise ValueError("unknown GADGET-4 parameter override")
    return ("\n".join(revised) + "\n").encode("ascii")


def run_gadget(workspace, inputs, header, ids, masses, protocol, selection, selected_binary):
    program = gzip.decompress((inputs / "Gadget4.gz").read_bytes())
    if pin(program) != selected_binary:
        raise ValueError("wrong GADGET-4 reference executable")
    write(workspace / "Gadget4", program)
    (workspace / "Gadget4").chmod(0o755)
    native = gzip.decompress((inputs / "initial.hdf5.gz").read_bytes())
    initial_pin = pin(native)
    if initial_pin["sha256"] != protocol["initial_hdf5_sha256"]:
        raise ValueError("different GADGET-4 initial HDF5")
    reference = workspace / "reference"
    reference.mkdir()
    first = reference / "snapshot_000.hdf5"
    write(first, native)
    parameters = gadget_parameters(inputs, selection, protocol.get("gadget_parameter_file", "gadget_c1_box32.txt"))
    write(workspace / "params.txt", parameters)
    write(Path("resolved-parameters.txt"), parameters)
    epochs = "".join(f"{a:.17g} 1\n" for a in protocol["scale_factors"])
    write(Path("epochs.txt"), epochs.encode("ascii"))
    write(workspace / "output_scale_factors.txt", epochs.encode("ascii"))
    env, _, _, _ = runtime(inputs, workspace)
    command = ["mpiexec", "-n", str(selection["ranks"]), "./Gadget4", "params.txt", "2", "0"]
    recorded = execute(command, workspace, env)
    read_log = b"READIC: Reading file `reference/snapshot_000"
    if pin(first.read_bytes()) != initial_pin or read_log not in Path("native.log").read_bytes():
        raise ValueError("GADGET-4 did not read the pinned initial snapshot")

    snapshots = []
    seen = []
    for file in sorted(reference.glob("snapshot_*.hdf5")):
        if file == first:
            continue
        with h5py.File(file, "r") as native_file:
            endpoint, size = snapshot_header(native_file, protocol["gadget_commit"])
            actual_a = endpoint["scale_factor"]
            matches = [i for i, a in enumerate(protocol["scale_factors"], 1)
                       if math.isclose(a, actual_a, rel_tol=0.0, abs_tol=protocol["epoch_absolute_tolerance"])]
            if len(matches) != 1 or matches[0] in seen or size != len(ids):
                raise ValueError(f"unexpected GADGET-4 native snapshot epoch {actual_a:.17g}")
            index = matches[0]
            seen.append(index)
            group = member(native_file, "PartType1", h5py.Group)
            coordinates = field(group, "Coordinates", (size, 3), "f", (4, 8))
            coordinates[coordinates == header["box_length"]] = 0.0
            output_ids = field(group, "ParticleIDs", (size,), "u", (4, 8))
            mass = endpoint["mass_table"][DM_TYPE]
            output_masses = np.full(size, mass) if mass else field(group, "Masses", (size,), "f", (4, 8))
            verify_particles(output_ids, output_masses, coordinates, ids, masses, header["box_length"])
        snapshots.append(publish_snapshot(index, file, "gadget4-hdf5", actual_a))
    if seen != list(range(1, len(protocol["scale_factors"]) + 1)):
        raise ValueError("GADGET-4 did not complete the entire registered snapshot sequence")
    return recorded, snapshots, None


def run(inputs):
    case = json.loads((inputs / "case.json").read_bytes())
    verify_inputs(inputs, case)
    protocol = json.loads((inputs / "validation.json").read_bytes())
    selection = protocol["selections"][case["selection"]]
    csv_body, header, ids, masses = read_common(inputs, protocol)
    workspace = Path("evolution").resolve()
    workspace.mkdir()
    if selection["engine"] == "rust":
        command, snapshots, steps = run_rust(workspace, inputs, csv_body, header, ids, masses, protocol,
                                              selection, case["binary"])
    else:
        command, snapshots, steps = run_gadget(workspace, inputs, header, ids, masses, protocol, selection,
                                                case["binary"])
    return dict(schema="openmhd-c1-evolution-v1", case=case, selection=selection, command=command,
                snapshots=snapshots, steps=steps, particles=len(ids), completed=True)


if __name__ == "__main__":
    try:
        result = run(Path(sys.argv[1]).resolve())
    except Exception as error:
        result = dict(completed=False, error_type=type(error).__name__, detail=str(error))
    write(Path("run.json"), (json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + "\n").encode())
    raise SystemExit(0 if result["completed"] else 1)
