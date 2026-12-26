"""Reconstruct and replay ID-based FoF overlap across the matched C1 histories."""

import argparse
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from matched_box_metrics import pin
from replay_matched_boxes import (
    ARCHIVE_REVISION, BOX64, BOX64_PROTOCOL, VERIFICATION, git_blob,
    replay_box64, require, verified_json,
)


HISTORY_SHA256 = "c5134bb43f8b9929f050c9191fe3f51924204184a9cf0a0b05846c63a89a26a9"


def pair_count(n):
    return n * (n - 1) // 2


def overlap_metrics(candidate, reference, cells, particles):
    """Sparse intersections use minimum member IDs, not volatile group indices."""
    def counts(groups):
        sizes = {g["leader"]: g["particles"] for g in groups}
        require(len(sizes) == len(groups) and sum(sizes.values()) <= particles
                and all(type(n) is int and n > 0 for n in sizes.values()), "invalid halo sizes")
        return sizes

    left, right = counts(candidate), counts(reference)
    remaining_left, remaining_right = left.copy(), right.copy()
    seen = set()
    shared_particles = shared_pairs = 0
    for a, b, n in cells:
        require(type(a) is int and type(b) is int and type(n) is int and n > 0
                and a in left and b in right and (a, b) not in seen, "invalid overlap cell")
        seen.add((a, b))
        remaining_left[a] -= n
        remaining_right[b] -= n
        require(remaining_left[a] >= 0 and remaining_right[b] >= 0, "halo membership exceeded")
        shared_particles += n
        shared_pairs += pair_count(n)
    require(all((leader, leader) in seen for leader in left.keys() & right.keys()),
            "common leader missing from its intersection")
    nc, nr = sum(left.values()), sum(right.values())
    require(nc + nr - shared_particles <= particles, "too many distinct particles")
    pc = sum(map(pair_count, left.values()))
    pr = sum(map(pair_count, right.values()))
    return dict(candidate_particles=nc, reference_particles=nr, common_particles=shared_particles,
                entered=nc-shared_particles, left=nr-shared_particles,
                candidate_pairs=pc, reference_pairs=pr, common_pairs=shared_pairs,
                added_pairs=pc-shared_pairs, lost_pairs=pr-shared_pairs)


def generate(root, protocol, report):
    """Only generation needs native inputs and the scientific Python stack."""
    import numpy as np
    from review_matched_box import csv_particles, particles_for_epoch
    from structure import fof_labels

    manifest = json.loads((root / "review-input.json").read_bytes())
    require(manifest == report["input"], "wrong epoch manifest")
    for filename, digest in manifest["inputs"].items():
        require(pin((root / filename).read_bytes())["sha256"] == digest, "wrong retained " + filename)
    raw = gzip.decompress((root / "particles.csv.gz").read_bytes())
    require(pin(raw)["sha256"] == protocol["initial_csv_sha256"], "wrong common input")
    ids, masses, _ = csv_particles(raw)
    require(len(ids) == protocol["particles"] and np.all(ids[1:] > ids[:-1])
            and np.isfinite(masses).all() and np.all(masses == masses[0]) and masses[0] > 0,
            "expected unique IDs and equal positive masses")
    policy = protocol["haloes"]
    cutoff = policy["count_edges"][0]
    partitions = {}
    for name in protocol["selections"]:
        pos, receipt = particles_for_epoch(root, name, protocol, manifest["epoch_index"], (ids, masses))
        require(receipt == report["receipts"][name], "snapshot not in archived comparison")
        labels = fof_labels(pos, masses, ids, protocol["box_length_mpc_over_h"],
                            policy["linking_length_over_spacing"])
        sizes = np.bincount(labels)
        leaders = np.full(len(sizes), np.iinfo(np.uint64).max, dtype=np.uint64)
        np.minimum.at(leaders, labels, ids)
        retained = sizes >= cutoff
        archive = report["haloes"][name]
        require(len(sizes) == archive["total_groups"] and
                sorted(zip(leaders[retained].tolist(), sizes[retained].tolist())) ==
                sorted((g["leader"], g["particles"]) for g in archive["retained_groups"]),
                "recomputed FoF catalogue differs from archive")
        partitions[name] = (leaders[labels], retained[labels])
    result = {}
    for key, pair in protocol["power"]["comparisons"].items():
        a, selected_a = partitions[pair["candidate"]]
        b, selected_b = partitions[pair["reference"]]
        keep = selected_a & selected_b
        cells, counts = np.unique(np.column_stack((a[keep], b[keep])), axis=0, return_counts=True)
        result[key] = [[i, j, n] for (i, j), n in zip(cells.tolist(), counts.tolist())]
    return result


def measure(inputs=None, record=None):
    """Bind all overlaps to the original protocols, snapshot receipts and gate verdicts."""
    require((inputs is None) != (record is None), "choose native generation or replay")
    replay_box64(git_blob)
    verification = json.loads(git_blob(f"{BOX64}/{VERIFICATION}"))
    protocol = verified_json(git_blob(f"{BOX64}/{BOX64_PROTOCOL}"),
                             verification["resolved_protocol"], BOX64_PROTOCOL)
    result = dict(schema="openmhd-c1-fof-history-v1", source=ARCHIVE_REVISION,
                  protocol=verification["resolved_protocol"], epochs=[])
    if record is not None:
        require(len(record["epochs"]) == len(verification["epochs"]), "wrong epoch count")
    for index, item in enumerate(verification["epochs"], start=1):
        path = item["path"]
        report = verified_json(git_blob(f"{BOX64}/{path}"), item["report"], path)
        cells = (generate(inputs / str(index), protocol, report) if inputs is not None else
                 record["epochs"][index - 1]["overlaps"])
        pairs = protocol["power"]["comparisons"]
        require(set(pairs) == set(cells), "missing or extra comparison")
        metrics = {}
        for key, pair in pairs.items():
            a, b = pair["candidate"], pair["reference"]
            powers = report["powers"][key]
            metrics[key] = dict(candidate=a, reference=b,
                                passed_bands=sum(p["passed"] is True for p in powers),
                                total_bands=len(powers),
                                **overlap_metrics(report["haloes"][a]["retained_groups"],
                                                  report["haloes"][b]["retained_groups"],
                                                  cells[key], protocol["particles"]))
        result["epochs"].append(dict(scale_factor=report["scale_factor"], report=item["report"],
                                     overlaps=cells, metrics=metrics))
    if record is not None:
        require(record == result, "history metrics or source pins differ")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--from-snapshots", type=Path, metavar="ROOT")
    args = parser.parse_args()
    if args.from_snapshots:
        data = measure(inputs=args.from_snapshots)
        with args.archive.open("x") as stream:
            json.dump(data, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
    else:
        raw = args.archive.read_bytes()
        require(pin(raw)["sha256"] == HISTORY_SHA256, "changed membership archive")
        data = measure(record=json.loads(raw))
    print("scale     comparison   bands   entered  left   added_pairs lost_pairs common_pairs")
    for epoch in data["epochs"]:
        for name, row in sorted(epoch["metrics"].items()):
            print(f"{epoch['scale_factor']:.6f}  {name:13} {row['passed_bands']}/{row['total_bands']}",
                  *(f"{row[k]:8}" for k in ("entered", "left", "added_pairs", "lost_pairs", "common_pairs")))
