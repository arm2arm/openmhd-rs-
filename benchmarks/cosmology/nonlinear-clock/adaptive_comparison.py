"""Measure full adaptive C1 snapshots against each other and the pinned GADGET run.

Run after the separate trajectory and receipt audit. Use single-threaded BLAS.
ROOT/CASE contains receipt.json and particles-000{1,2,3}.csv. MATCHED/{1,2,3}
contains the original matched inputs. --extract CASE EPOCH refreshes one
disposable mode/partition cache. A full review fills absent caches and writes
JSON to stdout. Remove ROOT/comparison-cache for a fresh independent reduction.
"""
import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent))
from matched_box_metrics import compare_halo_bins, pin

EPOCHS = (0.3535533905932738, 0.5946035575013605, 1.0)
MODES = (112, 926, 2510, 4977)
CASES = ("coarse", "fine", "local", "joint", "mesh", "gadget-force")
# The first entry in every pair is the candidate. Keep both clock axes
# separate and use the original 512-cubed fine radius for the mesh diagnostic.
PAIRS = {
    "coarse_fine": ("coarse", "fine", "rust_time"),
    "local_joint": ("local", "joint", "rust_time"),
    "coarse_local": ("coarse", "local", "rust_time"),
    "fine_joint": ("fine", "joint", "rust_time"),
    "mesh_joint": ("mesh", "joint", "rust_mesh"),
    "matched": ("joint", "gadget-force", "matched"),
}
CONTROLS = {
    "gadget_time": ("gadget-base", "gadget-time", "gadget_time"),
    "gadget_force": ("gadget-time", "gadget-force", "gadget_force"),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot_pin(record, case, index, body):
    name = f"particles-{index:04}.csv"
    require(case in CASES[:-1] and record["case"] == case and 1 <= index <= 3,
            "wrong adaptive case or epoch")
    digest = pin(body)["sha256"]
    require(record["files"][name] == digest, f"changed {case}/{name}")
    return digest


def signed(band):
    ref = band["reference_power"]
    return dict(band, signed_difference=band["candidate_power"]/ref - 1 if ref > 0 else None)


def summarize(epochs):
    """Missing comparisons are data errors. Unresolved bins fail the registered gate."""
    require([e["scale_factor"] for e in epochs] == list(EPOCHS), "wrong matched epochs")
    out = {}
    for epoch in epochs:
        require(set(epoch["snapshots"]) == set(CASES) and set(epoch["pairs"]) == set(PAIRS)
                and set(epoch["archived_controls"]) == set(CONTROLS), "missing or extra selection")
    for name, binding in {**PAIRS, **CONTROLS}.items():
        category = "pairs" if name in PAIRS else "archived_controls"
        passed = 0
        for index, epoch in enumerate(epochs, 1):
            row = epoch[category][name]
            require((row["candidate"], row["reference"], row["policy"]) == binding,
                    f"wrong comparison {name}")
            require(tuple(b["modes"] for b in row["power"]) == MODES, f"wrong bands {name}")
            passed += sum(b["passed"] is True and b["resolved"] is True for b in row["power"])
            bins = row["haloes"]
            if index == 3 and name != "gadget_force":
                require(isinstance(bins, dict) and set(bins) == {"128", "256"},
                        f"wrong final bins {name}")
            else:
                require(bins is None, f"unexpected halo test {name}")
        required = binding[2] in ("rust_time", "matched", "gadget_time")
        halo_pass = None if bins is None else all(
            h["passed"] is True and h["resolved"] is True for h in bins.values())
        out[name] = dict(passing_bands=passed, bands=12, haloes_passed=halo_pass,
                         haloes_required=required, passed=passed == 12 and (not required or halo_pass))
    return dict(comparisons=out, passed=all(row["passed"] for row in out.values()))


def archive():
    from replay_matched_boxes import (
        ARCHIVE_REVISION, BOX64, BOX64_PROTOCOL, git_blob, replay_box64,
    )

    def read(path):
        return git_blob(path, source="bundle")

    replay_box64(read)
    raw = read(f"{BOX64}/{BOX64_PROTOCOL}")
    plan = json.loads(raw)
    require(tuple(plan["scale_factors"]) == EPOCHS, "changed epoch schedule")
    reports = [read(f"{BOX64}/epoch-{i}.json") for i in range(1, 4)]
    source = dict(revision=ARCHIVE_REVISION, protocol=pin(raw), epochs=list(map(pin, reports)))
    return plan, list(map(json.loads, reports)), source


def common(folder, index, plan, report):
    import numpy as np
    from review_matched_box import csv_particles

    manifest = json.loads((folder / "review-input.json").read_bytes())
    require(manifest == report["input"] and manifest["epoch_index"] == index, "wrong matched epoch")
    for name in ("validation.json", "particles.csv.gz", "gadget-force.gz", "gadget-force.json"):
        require(pin((folder / name).read_bytes())["sha256"] == manifest["inputs"][name],
                f"changed matched input {name}")
    raw = gzip.decompress((folder / "particles.csv.gz").read_bytes())
    require(pin(raw)["sha256"] == plan["initial_csv_sha256"], "wrong initial catalogue")
    ids, masses, _ = csv_particles(raw)
    require(len(ids) == plan["particles"] and np.all(ids[1:] > ids[:-1])
            and np.all(masses == masses[0]) and np.isfinite(masses[0]) and masses[0] > 0,
            "invalid initial IDs or masses")
    return ids, masses


def snapshot(root, folder, case, index, plan, report, expected, modes, refresh):
    import numpy as np
    from review_matched_box import fourier, particles_for_epoch
    from replay_gravity_time_bins import read_particles
    from structure import fof_labels, PROTOCOL

    ids, mass = expected
    n, box = len(ids), plan["box_length_mpc_over_h"]
    if case == "gadget-force":
        x, receipt = particles_for_epoch(folder, case, plan, index, expected)
        require(receipt == report["receipts"][case], "wrong GADGET reference")
        digest = receipt["raw"]["sha256"]
        receipt_hash = report["input"]["inputs"][case + ".json"]
    else:
        raw = (root / case / "receipt.json").read_bytes()
        path = root / case / f"particles-{index:04}.csv"
        digest = snapshot_pin(json.loads(raw), case, index, path.read_bytes())
        receipt_hash = pin(raw)["sha256"]
    identity = dict(case=case, epoch=index, snapshot=digest, receipt=receipt_hash, protocol=PROTOCOL)
    cache = root / "comparison-cache" / f"{case}-{index}.npz"
    if cache.exists() and not refresh:
        with np.load(cache, allow_pickle=False) as data:
            require(json.loads(str(data["identity"])) == identity, f"stale cache {case}-{index}")
            labels, spectrum = data["labels"], data["spectrum"]
    else:
        if case != "gadget-force":
            data = read_particles(path, dict(particles=n, length_mpc_over_h=box), EPOCHS[index-1])
            require(np.array_equal(ids, data["id"]) and np.array_equal(mass, data["mass"]),
                    "changed adaptive IDs or masses")
            x = np.column_stack([data[a] for a in "xyz"])
        labels = fof_labels(x, mass, ids, box, plan["haloes"]["linking_length_over_spacing"])
        spectrum = fourier(x, mass, box, modes)
        cache.parent.mkdir(exist_ok=True)
        temporary = cache.with_suffix(".partial")
        with temporary.open("wb") as stream:
            np.savez(stream, identity=json.dumps(identity, sort_keys=True), labels=labels, spectrum=spectrum)
        temporary.replace(cache)
    require(labels.shape == (n,) and labels.dtype.kind == "i" and 0 <= labels.min()
            and labels.max() < n and np.all(np.bincount(labels) > 0)
            and spectrum.shape == (sum(MODES),) and spectrum.dtype == np.complex128
            and np.isfinite(spectrum).all(), "invalid partition or spectrum")
    return identity, labels, spectrum


def catalogue(labels, ids, mass, plan, original=None):
    import numpy as np
    from review_matched_box import halo_catalog

    policy, box = plan["haloes"], plan["box_length_mpc_over_h"]
    sizes = np.bincount(labels)
    leaders = np.full(len(sizes), np.iinfo(np.uint64).max, dtype=np.uint64)
    np.minimum.at(leaders, labels, ids)
    keep = np.flatnonzero(sizes >= policy["count_edges"][0])
    groups = [dict(leader=int(leaders[i]), particles=int(sizes[i]), mass=float(sizes[i]*mass[0]))
              for i in keep]
    linking = policy["linking_length_over_spacing"] * box / len(ids)**(1/3)
    # Omitted singletons and small groups contribute to no registered mass bin.
    result = halo_catalog(groups, linking, box, policy["count_edges"])
    result["total_groups"] = len(sizes)
    if original is not None:
        def inventory(items):
            return sorted((g["leader"], g["particles"]) for g in items)
        require(len(sizes) == original["total_groups"]
                and inventory(groups) == inventory(original["retained_groups"]),
                "GADGET halo partition disagrees with archive")
    del result["retained_groups"]
    return result


def compare_epoch(plan, report, snapshots, labels, spectra):
    from review_matched_box import compare_power
    from structure import membership

    power, box = plan["power"], plan["box_length_mpc_over_h"]
    final = report["scale_factor"] == plan["haloes"]["comparison_scale_factor"]
    pairs, controls = {}, {}
    for name, (a, b, policy) in PAIRS.items():
        bands, start = [], 0
        for n in MODES:
            part = slice(start, start + n)
            band = compare_power(spectra[a][part], spectra[b][part], box, report["poisson_power"],
                                 power, power["comparisons"][policy])
            bands.append(signed(band))
            start += n
        haloes = compare_halo_bins(snapshots[a]["catalogue"], snapshots[b]["catalogue"], plan) if final else None
        overlap = membership(labels[a], labels[b], plan["haloes"]["count_edges"])
        pairs[name] = dict(candidate=a, reference=b, policy=policy, power=bands,
                           haloes=haloes, membership=overlap)
    for name, (a, b, policy) in CONTROLS.items():
        registered = power["comparisons"][name]
        require((registered["candidate"], registered["reference"]) == (a, b), "wrong archived control")
        controls[name] = dict(candidate=a, reference=b, policy=policy,
                              power=list(map(signed, report["powers"][name])),
                              haloes=report["halo_tests"][name] if final and name == "gadget_time" else None)
    return dict(scale_factor=report["scale_factor"], snapshots=snapshots, pairs=pairs,
                archived_controls=controls)


def review(root, matched, extract=None):
    import numpy as np
    from review_matched_box import independent_modes

    plan, reports, source = archive()
    bands = independent_modes(plan["power"]["mode_edges"])
    require(tuple(map(len, bands)) == MODES, "unexpected Fourier mode list")
    modes = np.concatenate(bands)
    epochs = []
    for index, report in enumerate(reports, 1):
        if extract and index != int(extract[1]):
            continue
        folder = matched / str(index)
        expected = common(folder, index, plan, report)
        snapshots, labels, spectra = {}, {}, {}
        for case in CASES if not extract else [extract[0]]:
            identity, labels[case], spectra[case] = snapshot(
                root, folder, case, index, plan, report, expected, modes, bool(extract))
            original = report["haloes"][case] if case == "gadget-force" else None
            cat = catalogue(labels[case], *expected, plan, original)
            snapshots[case] = dict(identity, catalogue=cat)
            if extract:
                return snapshots[case]
        epochs.append(compare_epoch(plan, report, snapshots, labels, spectra))
    return dict(schema="openmhd-c1-adaptive-comparison-v1", source=source,
                mode_edges=plan["power"]["mode_edges"], halo_edges=plan["haloes"]["count_edges"],
                epochs=epochs, **summarize(epochs))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("matched", type=Path)
    parser.add_argument("--extract", nargs=2, metavar=("CASE", "EPOCH"))
    args = parser.parse_args()
    if args.extract and (args.extract[0] not in CASES or args.extract[1] not in ("1", "2", "3")):
        parser.error(f"choose a case from {CASES} and epoch 1, 2 or 3")
    result = review(args.root, args.matched, args.extract)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(int(not args.extract and not result["passed"]))
