"""Independent particle Fourier and periodic friends-of-friends comparison."""

import csv
import gzip
import io
import json
import math
from pathlib import Path
import sys

from matched_box_metrics import compare_halo_bins, compare_power_statistics, independent_mode_groups, pin


def csv_particles(body):
    import numpy as np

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
    import numpy as np

    return [np.asarray(band, dtype=np.int64).reshape(-1, 3) for band in independent_mode_groups(edges)]


def fourier(positions, masses, box, vectors):
    import numpy as np

    result = np.empty(len(vectors), dtype=np.complex128)
    weights = masses / math.fsum(masses)
    angle = (-math.tau / box) * positions
    for index in range(0, len(vectors), 24):
        block = vectors[index:index + 24]
        waves = np.exp(1j * (angle @ block.T))
        result[index:index + len(block)] = weights @ waves
    return result


def compare_power(candidate, reference, box, poisson, policy, limits):
    import numpy as np

    n = len(reference)
    if candidate.shape != reference.shape or n == 0:
        raise ValueError("Fourier comparison needs a shared nonempty mode list")
    volume = box**3
    c = float(np.mean(np.abs(candidate)**2) * volume)
    r = float(np.mean(np.abs(reference)**2) * volume)
    cross = float(np.mean((candidate * reference.conj()).real) * volume)
    return compare_power_statistics(n, c, r, cross, poisson, policy, limits)


def friends(positions, masses, identifiers, box, linking_ratio):
    import numpy as np
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.spatial import cKDTree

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
    import numpy as np

    counts, _ = np.histogram([group["particles"] for group in groups], bins=edges)
    bins = {str(lo): dict(low=lo, high=hi, groups=int(count), density_per_log_mass=float(count)/(box**3*math.log(hi/lo)))
            for lo, hi, count in zip(edges, edges[1:], counts)}
    return dict(linking_length=linking, total_groups=len(groups), bins=bins,
                retained_groups=[group for group in groups if group["particles"] >= edges[0]])


def particles_for_epoch(root, selection, protocol, epoch_index, expected):
    report = json.loads((root / (selection + ".json")).read_bytes())
    observed = report["record"]
    if (type(epoch_index) is not int or not 1 <= epoch_index <= len(protocol["scale_factors"])
            or len(observed["snapshots"]) != len(protocol["scale_factors"])):
        raise ValueError("wrong matched snapshot inventory")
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
        import h5py
        import numpy as np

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
    import numpy as np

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
    comparisons = {}
    for name, pair in protocol["power"]["comparisons"].items():
        a, b = pair["candidate"], pair["reference"]
        if a == b or a not in protocol["selections"] or b not in protocol["selections"]:
            raise ValueError("missing or identical endpoints for " + name)
        if a in selections and b in selections:
            comparisons[name] = pair
    if not comparisons:
        raise ValueError("empty comparison inventory")
    return selections, comparisons


# The 32³ coarse ladder is diagnostic. All other registered pairs have gates.
GATES = {"rust_time": (.01, .999), "rust_mesh": (.03, .99), "matched": (.05, .98),
         "gadget_time": (.01, .999), "gadget_force": (.01, .999)}
EPOCHS = [0.3535533905932738, 0.5946035575013605, 1.0]


def review_inventory(protocol, manifest):
    """Validate the directed roles and pins before opening any native snapshot."""
    scope = manifest.get("scope", "matched")
    selections, comparisons = review_selection(protocol, scope)
    index = manifest["epoch_index"]
    if type(index) is not int or not 1 <= index <= 3 or protocol["scale_factors"] != EPOCHS:
        raise ValueError("wrong matched epoch inventory")
    power, halo = protocol["power"], protocol["haloes"]
    side = {"openmhd-c1-box32-validation-v1": 32,
            "openmhd-c1-box64-matched-validation-v1": 64}.get(protocol.get("schema"))
    if side is None or protocol["particles"] != side**3:
        raise ValueError("unknown matched box inventory")
    edges = [1, 2, 4, 6, 8] if side == 32 else [2, 4, 8, 12, 16]
    if (power["mode_edges"] != edges or any(type(n) is not int for n in power["mode_edges"])
            or power["min_independent_modes"] != 12 or power["min_reference_to_poisson_ratio"] != 4
            or halo["comparison_scale_factor"] != EPOCHS[-1]
            or halo["count_edges"] != [64, 128, 256, 512, 1024, 2048, 4096, side**3+1]
            or halo["required_bin_lower_edges"] != [128, 256]
            or halo["linking_length_over_spacing"] != .2 or halo["min_reference_groups_per_bin"] != 20
            or halo["min_radius_in_fine_mesh_cells"] != 2 or halo["count_relative_tolerance"] != .15):
        raise ValueError("wrong registered power shells or halo bins")

    fine = halo.get("finest_rust_selection", "rust128-half")
    if side == 32 and fine == "rust128-half":
        rust = {"rust32": 32, "rust64": 64, "rust128": 128, fine: 128}
        pairs = {"rust_coarse": ("rust32", "rust64"), "rust_mesh": ("rust64", "rust128"),
                 "rust_time": ("rust128", fine)}
    elif side == 64 and fine == "rust512-half":
        rust = {"rust256": 256, "rust512": 512, fine: 512}
        pairs = {"rust_mesh": ("rust256", "rust512"), "rust_time": ("rust512", fine)}
    elif side == 64 and fine == "adaptive512-fine":
        # The original adaptive template holds eta fixed across the mesh pair.
        rust = {"adaptive256-fine": 256, "adaptive512": 512, fine: 512}
        pairs = {"rust_mesh": ("adaptive256-fine", fine), "rust_time": ("adaptive512", fine)}
    else:
        raise ValueError("wrong finest Rust selection")
    gadget = set()
    if scope == "matched":
        gadget = {"gadget-base", "gadget-time", "gadget-force"}
        pairs.update(gadget_time=("gadget-base", "gadget-time"),
                     gadget_force=("gadget-time", "gadget-force"), matched=(fine, "gadget-force"))
    if (set(selections) != set(rust) | gadget or set(comparisons) != set(pairs)
            or any(selections[k]["engine"] != "rust" or selections[k]["mesh"] != mesh
                   for k, mesh in rust.items())
            or any(selections[k]["engine"] != "gadget" for k in gadget)):
        raise ValueError("wrong matched selections or comparisons")
    for name, endpoints in pairs.items():
        pair = comparisons[name]
        limits = pair.get("relative_power_limit"), pair.get("coherence_min")
        if (pair["candidate"], pair["reference"]) != endpoints or limits != GATES.get(name, (None, None)):
            raise ValueError("wrong directed comparison or limits for " + name)
    required = {"validation.json", "particles.csv.gz"}
    required.update(k + suffix for k in selections for suffix in (".gz", ".json"))
    inputs = manifest["inputs"]
    if not isinstance(inputs, dict) or not required.issubset(inputs):
        raise ValueError("missing protocol, initial catalogue or selected snapshot pins")
    return selections, comparisons


def review_decisions(scope, powers, halo_tests, final):
    """Check each required shell and bin explicitly, even for Rust-only reviews."""
    gated = set(GATES) if scope == "matched" else {"rust_mesh", "rust_time"}
    if not gated.issubset(powers) or any(len(rows) != 4 for rows in powers.values()):
        raise ValueError("incomplete power checks")
    power_pass = all(row["passed"] is True for name in gated for row in powers[name])
    if not final:
        return power_pass, None
    required = {"rust_time", "matched", "gadget_time"} if scope == "matched" else {"rust_time"}
    if (not isinstance(halo_tests, dict) or set(halo_tests) != required
            or any(set(rows) != {"128", "256"} for rows in halo_tests.values())):
        raise ValueError("incomplete final halo checks")
    return power_pass, all(row["passed"] is True for rows in halo_tests.values() for row in rows.values())


def review(root, load_particles=particles_for_epoch):
    protocol = json.loads((root / "validation.json").read_bytes())
    manifest = json.loads((root / "review-input.json").read_bytes())
    epoch_index = manifest["epoch_index"]
    scope = manifest.get("scope", "matched")
    selections, comparisons = review_inventory(protocol, manifest)
    for path, digest in manifest["inputs"].items():
        if pin((root / path).read_bytes())["sha256"] != digest:
            raise ValueError("wrong retained input " + path)
    import numpy as np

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
    scale_factor = protocol["scale_factors"][epoch_index-1]
    final = scale_factor == halo_policy["comparison_scale_factor"]
    halo_tests = None
    if final:
        halo_tests = {label: compare_halo_bins(haloes[comparisons[label]["candidate"]],
                                             haloes[comparisons[label]["reference"]], protocol)
                      for label in ("gadget_time", "rust_time", "matched") if label in comparisons}
    power_pass, halo_pass = review_decisions(scope, powers, halo_tests, final)
    return dict(schema="openmhd-c1-matched-epoch-review-v1", input=manifest, scale_factor=scale_factor,
                receipts=receipts, poisson_power=float(poisson), powers=powers, haloes=haloes,
                halo_tests=halo_tests, power_passed=power_pass, haloes_passed=halo_pass, scope=scope)


if __name__ == "__main__":
    verdict = review(Path(sys.argv[1]))
    with Path(sys.argv[2]).open("x", encoding="utf-8") as stream:
        json.dump(verdict, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write("\n")
