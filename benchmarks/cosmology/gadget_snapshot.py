"""Convert a native periodic GADGET-4 dark-matter snapshot to the C1 CSV."""

import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re

import h5py
import numpy as np


CSV_COLUMNS = ("id", "mass", "x", "y", "z", "vx", "vy", "vz")
DM_TYPE = 1
CGS_GRAVITY = 6.6738e-8
MASS_TOLERANCE = 1e-6


def pin(data):
    return {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def member(group, name, kind):
    if not isinstance(group.get(name, getlink=True), h5py.HardLink):
        raise ValueError(f"missing or externally linked HDF5 member {name}")
    value = group[name]
    if not isinstance(value, kind):
        raise ValueError(f"wrong HDF5 member type for {name}")
    return value


def scalar(attributes, name, kinds):
    value = np.asarray(attributes[name])
    if value.ndim != 0 or value.dtype.kind not in kinds or not np.isfinite(value):
        raise ValueError(f"invalid scalar attribute {name}")
    return value.item()


def counts(attributes, name):
    vector = np.asarray(attributes[name])
    if vector.ndim != 1 or len(vector) <= DM_TYPE or vector.dtype.kind != "u":
        raise ValueError(f"invalid particle counts {name}")
    if any(n for i, n in enumerate(vector) if i != DM_TYPE):
        raise ValueError("C1 requires only type-1 dark matter")
    return tuple(map(int, vector))


def snapshot_header(snapshot, commit):
    header = member(snapshot, "Header", h5py.Group).attrs
    params = member(snapshot, "Parameters", h5py.Group).attrs
    config = member(snapshot, "Config", h5py.Group).attrs
    recorded_commit = header["Git_commit"]
    if isinstance(recorded_commit, bytes):
        recorded_commit = recorded_commit.decode("ascii")
    if recorded_commit != commit:
        raise ValueError("wrong GADGET-4 snapshot commit")
    if "PERIODIC" not in config or scalar(params, "ComovingIntegrationOn", "iu") != 1:
        raise ValueError("C1 requires periodic comoving integration")
    a = scalar(header, "Time", "f")
    z = scalar(header, "Redshift", "f")
    box_length = scalar(header, "BoxSize", "f")
    h0 = scalar(params, "Hubble", "f")
    omega_m = scalar(params, "Omega0", "f")
    omega_lambda = scalar(params, "OmegaLambda", "f")
    units = {name: scalar(params, name, "f") for name in (
        "HubbleParam", "UnitLength_in_cm", "UnitMass_in_g", "UnitVelocity_in_cm_per_s"
    )}
    if min(a, box_length, h0, *units.values()) <= 0.0 or not math.isclose(
        z, 1.0 / a - 1.0, rel_tol=1e-12, abs_tol=1e-12
    ):
        raise ValueError("invalid scale factor, redshift, box or code units")
    if not 0.0 < omega_m <= 1.0 or not math.isclose(
        omega_lambda, 1.0 - omega_m, rel_tol=0.0, abs_tol=1e-12
    ):
        raise ValueError("C1 requires a flat matter-plus-Lambda background")
    if box_length != scalar(params, "BoxSize", "f"):
        raise ValueError("box length disagrees between header and parameters")
    gravity_parameter = scalar(params, "GravityConstantInternal", "f")
    gravity = gravity_parameter
    if gravity == 0.0:
        gravity = (CGS_GRAVITY * units["UnitMass_in_g"]
                   / units["UnitLength_in_cm"] / units["UnitVelocity_in_cm_per_s"] ** 2)
    if not math.isfinite(gravity) or gravity <= 0.0:
        raise ValueError("invalid internal gravitational constant")
    total = counts(header, "NumPart_Total")
    here = counts(header, "NumPart_ThisFile")
    masses = np.asarray(header["MassTable"])
    if (len(here) != len(total) or masses.shape != (len(total),) or masses.dtype.kind != "f"
            or not np.isfinite(masses).all() or (masses < 0.0).any()):
        raise ValueError("inconsistent header particle types or masses")
    return dict(scale_factor=a, redshift=z, box_length=box_length, hubble_today=h0,
                gravitational_constant=gravity, gravity_parameter=gravity_parameter,
                omega_m=omega_m, omega_lambda=omega_lambda,
                units=units, totals=total, mass_table=tuple(map(float, masses)),
                files=scalar(header, "NumFilesPerSnapshot", "iu")), here[DM_TYPE]


def field(group, name, shape, dtype, widths):
    value = member(group, name, h5py.Dataset)
    if (value.shape != shape or value.dtype.kind != dtype or value.dtype.itemsize not in widths
            or value.is_virtual or value.external):
        raise ValueError(f"invalid particle dataset {name}")
    return value[...]


def import_snapshot(paths, *, commit, expected_count, expected_scale_factor):
    """Return deterministic CSV bytes and provenance from the same captured shards."""
    if not re.fullmatch(r"[0-9a-f]{40}", commit) or expected_count <= 0 or not (
        math.isfinite(expected_scale_factor) and expected_scale_factor > 0.0
    ):
        raise ValueError("provide the source commit, positive particle count and scale factor")
    paths = sorted(map(Path, paths))
    if not paths or len({path.name for path in paths}) != len(paths):
        raise ValueError("provide each snapshot shard exactly once")
    reference = None
    particles = {}
    shards = {}
    for path in paths:
        body = path.read_bytes()
        with h5py.File(io.BytesIO(body), "r") as snapshot:
            header, size = snapshot_header(snapshot, commit)
            if reference is None:
                reference = header
            if header != reference or header["files"] != len(paths) or header["totals"][DM_TYPE] != expected_count:
                raise ValueError("snapshot shard count or global header mismatch")
            if not math.isclose(header["scale_factor"], expected_scale_factor, rel_tol=1e-12):
                raise ValueError("unexpected snapshot scale factor")
            if len(particles) + size > expected_count:
                raise ValueError("snapshot shard particle counts exceed the total")
            groups = {name for name in snapshot if re.fullmatch(r"PartType[0-9]+", name)}
            if groups != ({"PartType1"} if size else set()):
                raise ValueError("particle groups disagree with the dark-matter inventory")
            shards[path.name] = {**pin(body), "particles": size}
            if not size:
                continue
            group = member(snapshot, "PartType1", h5py.Group)
            coordinates = field(group, "Coordinates", (size, 3), "f", (4, 8)).astype(np.float64)
            velocity = field(group, "Velocities", (size, 3), "f", (4, 8)).astype(np.float64)
            velocity *= math.sqrt(header["scale_factor"])
            ids = field(group, "ParticleIDs", (size,), "u", (4, 8))
            mass = header["mass_table"][DM_TYPE]
            if mass and "Masses" in group:
                raise ValueError("both a fixed mass and individual masses are present")
            masses = np.full(size, mass) if mass else field(group, "Masses", (size,), "f", (4, 8))
            length = header["box_length"]
            if not (np.isfinite(coordinates).all() and (coordinates >= 0.0).all()
                    and (coordinates <= length).all() and np.isfinite(velocity).all()
                    and np.isfinite(masses).all() and (masses > 0.0).all()):
                raise ValueError("non-finite or out-of-domain particle data")
            coordinates[coordinates == length] = 0.0
            for identity, mass_value, position, peculiar in zip(ids, masses, coordinates, velocity):
                key = int(identity)
                if key in particles:
                    raise ValueError("duplicate particle ID in snapshot")
                particles[key] = (float(mass_value), *map(float, position), *map(float, peculiar))
    if len(particles) != expected_count:
        raise ValueError("snapshot contains an incomplete particle inventory")
    observed_mass = math.fsum(row[0] for row in particles.values())
    background_mass = (3.0 * reference["hubble_today"] ** 2 * reference["omega_m"]
                       / (8.0 * math.pi * reference["gravitational_constant"]) * reference["box_length"] ** 3)
    if not math.isclose(observed_mass, background_mass, rel_tol=MASS_TOLERANCE):
        raise ValueError("particle mass differs from the flat background box mass")
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(CSV_COLUMNS)
    for identity in sorted(particles):
        writer.writerow((identity, *particles[identity]))
    data = buffer.getvalue().encode("ascii")
    return data, dict(schema="openmhd-c1-gadget4-snapshot-v1", gadget_commit=commit,
                      particles=len(particles), header=reference, observed_mass=observed_mass,
                      background_mass=background_mass, source_shards=shards, output=pin(data),
                      input_velocity="gadget-u", output_velocity="peculiar=sqrt(a)*u")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--commit", required=True, help="expected GADGET-4 source commit")
    parser.add_argument("--count", required=True, type=int, help="expected dark-matter particle count")
    parser.add_argument("--scale-factor", required=True, type=float, help="expected output scale factor")
    parser.add_argument("--output", required=True, type=Path, help="fresh output directory")
    parser.add_argument("snapshot", nargs="+", type=Path, help="all HDF5 shards of a single snapshot")
    args = parser.parse_args()
    try:
        data, receipt = import_snapshot(args.snapshot, commit=args.commit, expected_count=args.count,
                                        expected_scale_factor=args.scale_factor)
        args.output.mkdir()
        with (args.output / "particles.csv").open("xb") as stream:
            stream.write(data)
        with (args.output / "snapshot.json").open("x", encoding="utf-8") as stream:
            json.dump(receipt, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    except (KeyError, OSError, OverflowError, TypeError, ValueError) as error:
        parser.exit(1, f"GADGET-4 snapshot import failed: {error}\n")


if __name__ == "__main__":
    main()
