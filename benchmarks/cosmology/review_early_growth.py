"""Compare matched periodic displacements, peculiar velocities and Fourier bands."""

import csv
import gzip
import io
import json
import math
from pathlib import Path
import sys

import h5py
import numpy as np

from review_matched_box import (
    compare_power,
    csv_particles,
    fourier,
    independent_modes,
    particles_for_epoch,
    pin,
)


def velocities(root, name, epoch, expected_ids, receipt):
    raw = gzip.decompress((root / (name + ".gz")).read_bytes())
    if pin(raw) != receipt["raw"]:
        raise ValueError("different bytes for the matched velocity record")
    if name.startswith("gadget-"):
        with h5py.File(io.BytesIO(raw), "r") as native:
            data = native["PartType1"]
            ids = data["ParticleIDs"][...]
            velocity = math.sqrt(receipt["scale_factor"]) * data["Velocities"][...].astype(np.float64)
    else:
        rows = csv.reader(io.StringIO(raw.decode("ascii")))
        if next(rows) != ["id", "mass", "x", "y", "z", "vx", "vy", "vz", "qx", "qy", "qz"]:
            raise ValueError("unexpected cosmology output columns")
        records = list(rows)
        ids = np.asarray([int(row[0]) for row in records], dtype=np.uint64)
        velocity = np.asarray([row[5:8] for row in records], dtype=np.float64)
        canonical = np.asarray([row[8:11] for row in records], dtype=np.float64)
        if epoch != receipt["scale_factor"] or not np.array_equal(velocity, canonical / epoch):
            raise ValueError("inconsistent Rust canonical and peculiar velocity words")
    order = np.argsort(ids)
    if (not np.array_equal(ids[order], expected_ids)
            or velocity.shape != (len(ids), 3) or not np.isfinite(velocity).all()):
        raise ValueError("different original particle inventory or nonfinite velocity")
    return velocity[order]


def compare_vector(candidate, reference, mass):
    candidate_square = float(np.sum(mass[:, None] * candidate**2))
    reference_square = float(np.sum(mass[:, None] * reference**2))
    residual_square = float(np.sum(mass[:, None] * (candidate - reference)**2))
    dot = float(np.sum(mass[:, None] * candidate * reference))
    return dict(candidate_rms=math.sqrt(candidate_square), reference_rms=math.sqrt(reference_square),
                residual_rms=math.sqrt(residual_square),
                relative_residual=math.sqrt(residual_square / reference_square) if reference_square else None,
                response=dot / reference_square if reference_square else None,
                coherence=dot / math.sqrt(candidate_square * reference_square)
                if candidate_square and reference_square else None)


def review(root):
    plan = json.loads((root / "review-input.json").read_bytes())
    protocol = json.loads((root / "validation.json").read_bytes())
    for path, digest in plan["inputs"].items():
        if pin((root / path).read_bytes())["sha256"] != digest:
            raise ValueError("changed exact early-growth input " + path)
    if protocol["schema"] != "openmhd-c1-box32-early-growth-v1" or not 1 <= plan["epoch_index"] <= 3:
        raise ValueError("unexpected early-growth scope")
    initial = gzip.decompress((root / "particles.csv.gz").read_bytes())
    ids, mass, x0 = csv_particles(initial)
    if (len(ids) != protocol["particles"] or pin(initial)["sha256"] != protocol["initial_csv_sha256"]
            or np.any(ids[1:] <= ids[:-1]) or not np.all(mass == mass[0]) or mass[0] <= 0):
        raise ValueError("original sorted equal-mass particles required")
    box = protocol["box_length_mpc_over_h"]
    weights = mass / math.fsum(mass)
    poisson = box**3 * np.sum(weights**2)
    index = plan["epoch_index"]
    epoch = protocol["scale_factors"][index - 1]
    policy = protocol["power"]
    bands = independent_modes(policy["mode_edges"])
    vectors = np.concatenate(bands)
    offsets = np.cumsum([0, *map(len, bands)])
    receipts, speeds, displacement, spectra = {}, {}, {}, {}
    for label in protocol["selections"]:
        positions, receipts[label] = particles_for_epoch(root, label, protocol, index, (ids, mass))
        speeds[label] = velocities(root, label, epoch, ids, receipts[label])
        displacement[label] = (positions - x0 + box / 2) % box - box / 2
        values = fourier(positions, mass, box, vectors)
        spectra[label] = [values[a:b] for a, b in zip(offsets, offsets[1:])]
    if len({item["uuid"] for item in receipts.values()}) != len(receipts):
        raise ValueError("all early comparisons need distinct native workflows")
    results = {}
    for label, definitions in policy["comparisons"].items():
        candidate, reference = (definitions[key] for key in ("candidate", "reference"))
        results[label] = dict(
            displacement=compare_vector(displacement[candidate], displacement[reference], weights),
            peculiar_velocity=compare_vector(speeds[candidate], speeds[reference], weights),
            power=[compare_power(c, r, box, poisson, policy, definitions)
                   for c, r in zip(spectra[candidate], spectra[reference])],
        )
    return dict(schema="openmhd-c1-early-growth-review-v1", input=plan, scale_factor=epoch,
                receipts=receipts, comparisons=results, milestone_qualification=False)


if __name__ == "__main__":
    root, output = map(Path, sys.argv[1:])
    verdict = review(root)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(verdict, stream, indent=2, allow_nan=False)
        stream.write("\n")
