"""Run a GADGET-4 reference from the frozen L50 initial conditions."""

import math
import os
from pathlib import Path
import subprocess
import sys
import time

import h5py
import numpy as np

from gadget_snapshot import snapshot_header
from run_adaptive_interval import pin, read, require, save


EXCLUDED_PARAMETERS = {
    "NSample", "GridSize", "Seed", "SphereMode", "PowerSpectrumType",
    "ReNormalizeInputSpectrum", "PrimordialIndex", "ShapeGamma", "Sigma8",
    "PowerSpectrumFile", "InputSpectrum_UnitLength_in_cm",
    "ActivePartFracForPMinsteadOfEwald",
}


def build_parameters(folder, settings, epochs, wall_seconds):
    require(len(epochs) >= 2 and all(math.log(b / a) >= settings["MaxSizeTimestep"]
                                   for a, b in zip(epochs, epochs[1:])),
            "output spacing covers the native maximum timestep")
    source = Path("gadget_c1_box128.txt")
    values = {}
    for line in source.read_text().splitlines():
        parts = line.split()
        if parts and not line.startswith("%") and parts[0] not in EXCLUDED_PARAMETERS:
            require(len(parts) == 2 and parts[0] not in values, "unique original GADGET parameter")
            values[parts[0]] = parts[1]
    values.update(settings, InitCondFile="../initial.hdf5", OutputDir="output",
                  TimeMax=epochs[-1], TimeLimitCPU=wall_seconds, CpuTimeBetRestartFile=1200)
    parameters = folder / "parameters.txt"
    parameters.write_text("".join(f"{key} {value}\n" for key, value in values.items()))
    (folder / values["OutputListFilename"]).write_text("".join(f"{epoch!r}\n" for epoch in epochs))
    return parameters


def snapshot(path, plan):
    with h5py.File(path, "r") as native:
        header, count = snapshot_header(native, plan["gadget_commit"])
        group = native["PartType1"]
        ids = group["ParticleIDs"][...]
        xyz = group["Coordinates"][...]
        velocities = group["Velocities"][...]
        require(header["totals"] == (0, count) and count == plan["initial"]["particles"]
                and header["box_length"] == plan["initial"]["box_length"] and header["files"] == 1
                and ids.shape == (count,) and xyz.shape == velocities.shape == (count, 3)
                and np.isfinite(xyz).all() and np.isfinite(velocities).all()
                and ((xyz >= 0.0) & (xyz <= header["box_length"])).all(), "complete periodic dark-matter shard")
        order = np.argsort(ids)
        ids = ids[order]
        require(np.all(ids[1:] > ids[:-1]), "unique particle IDs")
        mass = header["mass_table"][1]
        masses = np.full(count, mass) if mass else group["Masses"][...][order]
        require(np.isfinite(masses).all() and (masses > 0.0).all(), "finite positive particle masses")
        config = native["Config"].attrs
        mesh = int(config["PMGRID"])
        generated = "CREATE_GRID" in config or "NGENIC" in config
        split_clock = "TREEPM_NOTIMESPLIT" not in config
    return dict(header=header, ids=ids, masses=masses, coordinates=xyz[order],
                velocity=velocities[order], mesh=mesh, generated=generated, split_clock=split_clock)


def verify_outputs(folder, plan, epochs, settings):
    initial = snapshot(Path("initial.hdf5"), plan)
    length = initial["header"]["box_length"]
    require(initial["header"]["scale_factor"] == epochs[0], "original high-redshift epoch")
    files = sorted((folder / "output").glob("snapshot_*.hdf5"))
    require(len(files) == len(epochs), "complete reference output schedule")
    summaries = []
    for index, (file, requested) in enumerate(zip(files, epochs)):
        stage = snapshot(file, plan)
        actual = stage["header"]["scale_factor"]
        require(np.array_equal(stage["ids"], initial["ids"])
                and np.array_equal(stage["masses"], initial["masses"])
                and stage["mesh"] == plan["force_mesh"] and not stage["generated"] and stage["split_clock"],
                "matching IDs and masses with the independent reference configuration")
        require(all(stage["header"][key] == initial["header"][key] for key in
                    ("units", "box_length", "omega_m", "omega_lambda", "hubble_today", "gravitational_constant")),
                "same box, background and physical units")
        require(abs(math.log(actual / requested)) <= 0.5 * settings["MaxSizeTimestep"] + 1e-14
                and (not summaries or actual > summaries[-1]["scale_factor"]), "synchronized output ordinal")
        if index == 0:
            difference = stage["coordinates"] - initial["coordinates"]
            difference -= length * np.rint(difference / length)
            compare_speed = max(1.0, float(np.max(np.abs(initial["velocity"]))))
            require(actual == epochs[0] and np.max(np.abs(difference)) <= 32 * math.ulp(length)
                    and np.max(np.abs(stage["velocity"] - initial["velocity"])) <= 32 * math.ulp(compare_speed),
                    "native integrator loads the frozen positions and velocities")
        summaries.append(dict(name=file.name, requested=requested, scale_factor=actual, raw=pin(file)))
    require(abs(math.log(summaries[-1]["scale_factor"] / epochs[-1])) <= 1e-12, "reached full requested interval")
    return summaries


def run(plan, selection):
    initial = Path("initial.hdf5")
    executable = Path("gadget/Gadget4").resolve()
    require(pin(initial) == plan["initial"]["hdf5"], "pinned native L50 initial conditions")
    if selection == "canary":
        resources = plan["canary"]
        epochs = [plan["initial"]["scale_factor"], resources["end"]]
        settings = plan["selections"]["gadget-force"]
    else:
        resources = plan["resources"]
        epochs = plan["epochs"]
        settings = plan["selections"][selection]
        prior = read(Path("canary/verified.json"))
        require(prior["plan"] == pin(Path("plan.json")) and prior["binary"] == pin(executable)
                and prior["initial"] == plan["initial"]["hdf5"], "verified canary source, binary and input")
    ranks = int(os.environ["SLURM_NTASKS"])
    require(ranks == resources["ranks"] and int(os.environ["SLURM_NNODES"]) == 1, "registered MPI allocation")
    folder = Path(selection)
    folder.mkdir()
    (folder / "output").mkdir()
    parameters = build_parameters(folder, settings, epochs, resources["wall_seconds"])
    command = ["mpiexec", "--bind-to", "core", "--mca", "pml", "ob1", "--mca", "btl", "self,sm",
               "-n", str(ranks), str(executable), parameters.name, "0"]
    provenance = dict(binary=pin(executable), initial=pin(initial), plan=pin(Path("plan.json")),
                      job_id=os.environ["SLURM_JOB_ID"], selection=selection, argv=command,
                      parameters=pin(parameters), settings=settings, ranks=ranks)
    save(folder / "intent.json", provenance)
    started = time.monotonic()
    log = folder / "native.log"
    with log.open("xb") as stream:
        child = subprocess.run(command, cwd=folder, stdout=stream, stderr=subprocess.STDOUT, check=False)
    actual = dict(returncode=child.returncode, elapsed_seconds=time.monotonic() - started, log=pin(log))
    save(folder / "command.json", actual)
    require(child.returncode == 0, "native GADGET-4 completion")
    snapshots = verify_outputs(folder, plan, epochs, settings)
    require(pin(executable) == provenance["binary"] and pin(initial) == provenance["initial"],
            "settled binary and input identities")
    save(folder / "verified.json", dict(provenance, process=actual, snapshots=snapshots, c1_qualified=False))


if __name__ == "__main__":
    registered = read(Path("plan.json"))
    require(registered["schema"] == "openmhd-c1-box128-gadget-reference-v1", "registered L50 reference")
    run(registered, sys.argv[1])
