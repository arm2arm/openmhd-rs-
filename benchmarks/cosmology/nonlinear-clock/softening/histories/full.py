"""Recompute the synchronized time and force comparisons from the original particle files."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

import release
import response
import short
import history as h
import adaptive_packets
from review_matched_box import fourier, independent_modes
from structure import fof_labels, PROTOCOL

require = h.require


def check_records(root, centre, jobs):
    """Audit the original five histories and every admitted force comparison."""
    current = short.inventory("full", jobs)
    outer = json.loads((h.HERE/"full"/"provenance.json").read_bytes())["runs"]
    records = {}
    folders = {}
    for key, job in jobs.items():
        run = outer[key]
        require(all(job[k] == run[k] for k in ("name", "args", "threads", "cpu", "memory", "inputs",
                                               "command_sha256", "image_sha256")), "wrong launch "+key)
        short.replay(root, "full", key, current[key])
        records[key] = current[key]
        folders[key] = root/"full"/key
    for key, (_, row) in adaptive_packets.receipts(False).items():
        if key in h.CLOCKS:
            adaptive_packets.replay(centre/key, key, False, row)
            records[key] = row
            folders[key] = centre/key
    for key, record in records.items():
        require(record["files"]["particles-0000.csv"] == h.base.INITIAL
                and record["clock"]["mixed_steps"] > 0 and record["binary"] == h.base.SOLVER,
                "unmatched initial conditions or unmixed time bins "+key)
    return records, folders


def epoch(index, plan, records, folders, admitted):
    """Extract aligned snapshots and independent modes and groups anew for one epoch."""
    a = h.base.EPOCHS[index-1]
    name = f"particles-{index:04}.csv"
    modes = independent_modes(plan["power"]["mode_edges"])
    require(tuple(map(len, modes)) == response.adaptive.MODES, "unexpected mode count")
    vectors = np.concatenate(modes)
    box = plan["box_length_mpc_over_h"]
    window = dict(particles=plan["particles"], length_mpc_over_h=box)

    def read(key):
        path = folders[key]/name
        require(short.digest(path) == records[key]["files"][name], "snapshot changed "+key)
        state = short.old.read_particles(path, window, a)
        x = np.column_stack([state[k] for k in "xyz"])
        labels = fof_labels(x, state["mass"], state["id"], box, plan["haloes"]["linking_length_over_spacing"])
        return key, state, labels, fourier(x, state["mass"], box, vectors)

    particles, groups, spectra = {}, {}, {}
    with ThreadPoolExecutor(4) as pool:
        for key, state, labels, modes in pool.map(read, records):
            particles[key], groups[key], spectra[key] = state, labels, modes
    result = response.compare_epoch(plan, index, particles, groups, spectra, admitted)
    result["snapshot_sha256"] = {key: record["files"][name] for key, record in records.items()}
    return result


def compare(root, centre):
    admitted, jobs = release.launch()
    plan, _, source = response.adaptive.archive()
    require(source["protocol"]["sha256"] == PROTOCOL, "protocol identity")
    records, folders = check_records(root, centre, jobs)
    epochs = [epoch(i, plan, records, folders, admitted) for i in range(1, 4)]
    return dict(binary=h.base.SOLVER, matched_protocol=PROTOCOL, epochs=epochs,
                summary=response.summarize(epochs, admitted),
                provenance=dict(release=short.digest(h.HERE/"launch.json"),
                                middle=short.digest(adaptive_packets.STORE/"full"/"provenance.json"),
                                outer=short.digest(h.HERE/"full"/"provenance.json")))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory with full/KEY/ for admitted outer cases")
    parser.add_argument("centre", type=Path, help="directory with the original adaptive CASE/ histories")
    opts = parser.parse_args()
    try:
        report = compare(opts.root, opts.centre)
        print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))
    sys.exit(0 if report["summary"]["passed"] else 1)
