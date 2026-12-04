"""Independent particle Fourier and periodic friends-of-friends comparison."""

import csv
import gzip
from itertools import product
import hashlib
import io
import json
import math
from pathlib import Path
import sys

import h5py
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def csv_particles(body):
    rows = csv.reader(io.StringIO(body.decode("ascii")))
    if next(rows)[:5] != ["id", "mass", "x", "y", "z"]:
        raise ValueError("unexpected C1 particle columns")
    identifiers, masses, positions = [], [], []
    for row in rows:
        identifiers.append(int(row[0]))
        masses.append(float(row[1]))
        positions.append(tuple(map(float, row[2:5])))
    return np.array(identifiers, dtype=np.uint64), np.asarray(masses), np.asarray(positions)


def independent_modes(edges):
    upper = edges[-1]
    bands = [[] for _ in edges[1:]]
    for direction in product(range(-upper, upper + 1), repeat=3):
        if direction <= (0, 0, 0):
            continue
        radius_squared = sum(component**2 for component in direction)
        for i, (low, high) in enumerate(zip(edges, edges[1:])):
            if low**2 <= radius_squared < high**2 or (high == upper and radius_squared == high**2):
                bands[i].append(direction)
                break
    return [np.asarray(band, dtype=np.int64).reshape(-1, 3) for band in bands]


def fourier(positions, masses, box, vectors):
    result = np.empty(len(vectors), dtype=np.complex128)
    weights = masses / math.fsum(masses)
    angle = (-math.tau / box) * positions
    for index in range(0, len(vectors), 24):
        block = vectors[index:index + 24]
        waves = np.exp(1j * (angle @ block.T))
        result[index:index + len(block)] = weights @ waves
    return result


def compare_power(candidate, reference, box, poisson, policy, limits):
    n = len(reference)
    if candidate.shape != reference.shape or n == 0:
        raise ValueError("Fourier comparison needs a shared nonempty mode list")
    volume = box**3
    c = float(np.mean(np.abs(candidate)**2) * volume)
    r = float(np.mean(np.abs(reference)**2) * volume)
    cross = float(np.mean((candidate * reference.conj()).real) * volume)
    coherence = float(np.clip(cross / math.sqrt(c*r), -1.0, 1.0)) if min(c, r) > 0.0 else None
    difference = abs(c/r - 1.0) if r > 0.0 else None
    resolved = bool(n >= policy["min_independent_modes"] and r > policy["min_reference_to_poisson_ratio"] * poisson)
    passed = None
    if "relative_power_limit" in limits:
        passed = (resolved and difference is not None and difference <= limits["relative_power_limit"]
                  and coherence is not None and coherence >= limits["coherence_min"])
    return dict(modes=n, candidate_power=c, reference_power=r, cross_power=cross, coherence=coherence,
                relative_difference=difference, resolved=resolved, passed=passed)


def friends(positions, masses, identifiers, box, linking_ratio):
    linking = linking_ratio * box / len(positions) ** (1.0/3.0)
    pairs = cKDTree(positions, boxsize=box).query_pairs(linking, output_type="ndarray")
    graph = coo_matrix((np.ones(len(pairs), dtype=bool), (pairs[:, 0], pairs[:, 1])),
                       shape=(len(positions), len(positions))).tocsr()
    components, labels = connected_components(graph, directed=False)
    counts = np.bincount(labels, minlength=components)
    group_masses = np.bincount(labels, weights=masses, minlength=components)
    leaders = np.full(components, np.iinfo(np.uint64).max, dtype=np.uint64)
    np.minimum.at(leaders, labels, identifiers)
    order = np.lexsort((leaders, -counts))
    groups = [dict(leader=int(leaders[i]), particles=int(counts[i]), mass=float(group_masses[i])) for i in order]
    return groups, linking


def halo_catalog(groups, linking, box, edges):
    counts, _ = np.histogram([group["particles"] for group in groups], bins=edges)
    bins = {str(lo): dict(low=lo, high=hi, groups=int(count), density_per_log_mass=float(count)/(box**3*math.log(hi/lo)))
            for lo, hi, count in zip(edges, edges[1:], counts)}
    return dict(linking_length=linking, total_groups=len(groups), bins=bins,
                retained_groups=[group for group in groups if group["particles"] >= edges[0]])


def compare_halo_bins(candidate, reference, protocol):
    policy = protocol["haloes"]
    fine = protocol["selections"][policy.get("finest_rust_selection", "rust128-half")]["mesh"]
    compared = {}
    for lower in policy["required_bin_lower_edges"]:
        a = candidate["bins"][str(lower)]["groups"]
        b = reference["bins"][str(lower)]["groups"]
        radius = fine * (3.0*lower/(800.0*math.pi*protocol["particles"])) ** (1.0/3.0)
        count_limit = max(policy["count_relative_tolerance"] * b, math.sqrt(b))
        resolved = (radius >= policy["min_radius_in_fine_mesh_cells"]
                    and b >= policy["min_reference_groups_per_bin"])
        compared[str(lower)] = dict(candidate=a, reference=b, count_limit=count_limit,
                                   radius_in_fine_mesh_cells=radius, resolved=resolved,
                                   passed=resolved and abs(a-b) <= count_limit)
    return compared


def particles_for_epoch(root, selection, protocol, epoch_index, expected):
    report = json.loads((root / (selection + ".json")).read_bytes())
    observed = report["record"]
    row = observed["snapshots"][epoch_index - 1]
    body = (root / (selection + ".gz")).read_bytes()
    raw = gzip.decompress(body)
    if (observed["completed"] is not True or observed["case"]["selection"] != selection
            or observed["selection"] != protocol["selections"][selection]
            or row["name"] != f"snapshot-{epoch_index:02}.gz" or row["compressed"] != pin(body)
            or report["workflow"]["outputs"][row["name"]] != row["compressed"] or row["raw"] != pin(raw)
            or not math.isclose(protocol["scale_factors"][epoch_index-1], row["scale_factor"],
                                rel_tol=0.0, abs_tol=protocol["epoch_absolute_tolerance"])):
        raise ValueError("wrong physical run or exact snapshot body")
    box = protocol["box_length_mpc_over_h"]
    if row["format"] == "gadget4-hdf5" and observed["selection"]["engine"] == "gadget":
        with h5py.File(io.BytesIO(raw), "r") as native:
            head = native["Header"].attrs
            commit = head["Git_commit"]
            if isinstance(commit, bytes):
                commit = commit.decode("ascii")
            if head["Time"] != row["scale_factor"] or head["BoxSize"] != box or commit != protocol["gadget_commit"]:
                raise ValueError("different native GADGET-4 epoch, box or source")
            data = native["PartType1"]
            ids, positions = data["ParticleIDs"][...], data["Coordinates"][...]
            mass = head["MassTable"][1]
            masses = np.full(len(ids), mass) if mass else data["Masses"][...]
            positions[positions == box] = 0.0
    elif row["format"] == "openmhd-c1-particle-csv" and observed["selection"]["engine"] == "rust":
        ids, masses, positions = csv_particles(raw)
    else:
        raise ValueError("mismatched particle format and engine")
    positions = ordered_positions(ids, masses, positions, box, expected)
    return positions, dict(uuid=report["workflow"]["uuid"], raw=row["raw"], scale_factor=row["scale_factor"])


def ordered_positions(ids, masses, positions, box, expected):
    order = np.argsort(ids)
    if (not np.array_equal(ids[order], expected[0]) or not np.array_equal(masses[order], expected[1])
            or positions.shape != (len(ids), 3) or not np.isfinite(positions).all()
            or np.any(positions < 0.0) or np.any(positions >= box)):
        raise ValueError("evolved particle IDs, masses or periodic geometry differ from the common input")
    return positions[order]


def review_selection(protocol, scope):
    selections = protocol["selections"]
    if scope == "rust-refinement":
        selections = {name: selection for name, selection in selections.items() if selection["engine"] == "rust"}
    elif scope != "matched":
        raise ValueError("unrecognized C1 reviewer scope")
    comparisons = {name: pair for name, pair in protocol["power"]["comparisons"].items()
                   if pair["candidate"] in selections and pair["reference"] in selections}
    return selections, comparisons


def review(root, load_particles=particles_for_epoch):
    protocol = json.loads((root / "validation.json").read_bytes())
    manifest = json.loads((root / "review-input.json").read_bytes())
    epoch_index = manifest["epoch_index"]
    scope = manifest.get("scope", "matched")
    selections, comparisons = review_selection(protocol, scope)
    for path, digest in manifest["inputs"].items():
        if pin((root / path).read_bytes())["sha256"] != digest:
            raise ValueError("wrong retained input " + path)
    body = gzip.decompress((root / "particles.csv.gz").read_bytes())
    initial_ids, masses, _ = csv_particles(body)
    if (pin(body)["sha256"] != protocol["initial_csv_sha256"] or len(initial_ids) != protocol["particles"]
            or np.any(initial_ids[1:] <= initial_ids[:-1]) or not np.isfinite(masses).all()
            or np.any(masses <= 0.0) or not np.all(masses == masses[0])):
        raise ValueError("registered equal-mass common initial particle catalogue required")
    box = protocol["box_length_mpc_over_h"]
    power_policy = protocol["power"]
    halo_policy = protocol["haloes"]
    modes = independent_modes(power_policy["mode_edges"])
    poisson = box**3 * np.sum((masses/math.fsum(masses))**2)
    modes_all = np.concatenate(modes)
    offsets = np.cumsum([0, *map(len, modes)])
    spectra, haloes, receipts = {}, {}, {}
    for label in selections:
        positions, receipts[label] = load_particles(root, label, protocol, epoch_index, (initial_ids, masses))
        values = fourier(positions, masses, box, modes_all)
        spectra[label] = [values[a:b] for a, b in zip(offsets, offsets[1:])]
        groups, linking = friends(positions, masses, initial_ids, box, halo_policy["linking_length_over_spacing"])
        haloes[label] = halo_catalog(groups, linking, box, halo_policy["count_edges"])
    identities = {("reana", row["uuid"]) if "uuid" in row else ("slurm", row["job_id"])
                  for row in receipts.values()}
    if len(identities) != len(receipts):
        raise ValueError("C1 comparisons need distinct native jobs for each selected run")
    powers = {label: [compare_power(c, r, box, poisson, power_policy, pair)
                      for c, r in zip(spectra[pair["candidate"]], spectra[pair["reference"]])]
              for label, pair in comparisons.items()}
    power_pass = all(row["passed"] for name, pair in comparisons.items()
                     if "relative_power_limit" in pair for row in powers[name])
    scale_factor = protocol["scale_factors"][epoch_index-1]
    halo_tests, halo_pass = None, None
    if scale_factor == halo_policy["comparison_scale_factor"]:
        halo_tests = {label: compare_halo_bins(haloes[comparisons[label]["candidate"]],
                                             haloes[comparisons[label]["reference"]], protocol)
                      for label in ("gadget_time", "rust_time", "matched") if label in comparisons}
        halo_pass = all(row["passed"] for comparison in halo_tests.values() for row in comparison.values())
    return dict(schema="openmhd-c1-matched-epoch-review-v1", input=manifest, scale_factor=scale_factor,
                receipts=receipts, poisson_power=float(poisson), powers=powers, haloes=haloes,
                halo_tests=halo_tests, power_passed=power_pass, haloes_passed=halo_pass, scope=scope)


if __name__ == "__main__":
    verdict = review(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x", encoding="utf-8") as stream:
        json.dump(verdict, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
