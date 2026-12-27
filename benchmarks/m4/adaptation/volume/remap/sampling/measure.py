#!/usr/bin/env python3
"""Measure initial-site refinement on one archived REANA trajectory. No evolution."""

import argparse
from hashlib import sha256
import json
import lzma
import resource
import sys

import numpy as np

from sampling import Blocks, Donors, Fan, VOLUME, centroids
from sample import Mesh, cic, peak, require, tetra_rules
from review import parse


REFERENCE = VOLUME.parents[3] / "tests/reference/m4_volume_cic/0971eb5da1"
CASES = ("mixed-4", "mixed-8", "mixed-16", "fixed-8", "off-8")
INDEX = "b8be1a7660aa96a045b738bc3a0ff85a53a9911a28a6014cd60217e73b960eb7"
LEVELS = ("centroid", "4", "32", "256")


def trace(key):
    index = (REFERENCE / "index.json").read_bytes()
    require(sha256(index).hexdigest() == INDEX, "unregistered index")
    meta = json.loads(index)
    for name in ("review.py", "sample.py", "overlap.py"):
        require(sha256((VOLUME / name).read_bytes()).hexdigest() == meta["scripts"][name],
                f"changed archive reader {name}")
    path = REFERENCE / "traces.xz"
    require(sha256(path.read_bytes()).hexdigest() == meta["sha256"], "archive digest")
    job = meta["cases"][key]["reana"]
    require(job["status"] == 0, "source execution failed")
    with lzma.open(path, "rb") as stream:
        for case in meta["cases"]:
            if case == "resume-8":
                continue  # The archive coalesces its byte-identical mixed-8 replay.
            for system in ("slurm", "reana"):
                tag, platform, length = stream.readline().split()
                require((tag.decode(), platform.decode()) == (case, system)
                        and 0 < int(length) < 10**7, "unexpected trace header")
                if (case, system) != (key, "reana"):
                    stream.seek(int(length), 1)
                    stream.seek(int(stream.readline()), 1)
                    continue
                raw = stream.read(int(length))
                size = int(stream.readline())
                require(0 < size < 100000, "invalid archived report size")
                old = json.loads(stream.read(size))
                require(sha256(raw).hexdigest() == old["trace"] == job["trace"]
                        and old["spatial_pass"] and len(old["frames"]) == 9, "source prerequisite")
                return raw, old
    raise ValueError("missing trajectory")


def frames(raw, mesh, mode):
    lines = iter(raw.decode("ascii").splitlines())
    for i in range(9):
        label = "START" if i == 0 else ("EDIT" if i % 2 else "END")
        count = 64 if not i or mode == "fixed" else 65 - ((i - 1) // 2) % 2
        if label == "END":
            require(next(lines).startswith("KDK "), "missing interval")
        f = parse(lines, mesh, count, label, i // 2)
        if label == "END":
            require(next(lines).startswith("HASH "), "missing checkpoint")
        yield label, f
    require(next(lines, None) is None, "trailing records")


def solve(mesh, rows, dark, mass):
    require(np.min(rows) >= 0 and peak(rows.sum(axis=1) - 1) < 1e-11, "CIC partition")
    force, phi = mesh.solve(np.concatenate((rows, dark)), mass)
    require(np.isfinite(force).all() and np.isfinite(phi).all()
            and peak(mass @ force) <= 1e-10, "nonreciprocal force")
    return force, float(0.5 * (mass @ phi))


def errors(delta):
    """Vector RMS, with each species weighted independently."""
    return [float(np.sqrt(np.mean(np.sum(a * a, axis=1)))) for a in (delta[:-64], delta[-64:])]


def compare(mesh, f, reference, dark, mass, fresh, retained, archived, prior):
    fg, _ = solve(mesh, fresh, dark, mass)
    rg, energy = solve(mesh, retained, dark, mass)
    grid = mass[:-64] @ retained
    current = errors(fg - reference)
    l1 = float(np.mean(np.sum(np.abs(fresh - f["rows"]), axis=1)))
    require(peak(np.array([*current, l1]) - archived) <= 1e-10, "archived fresh quadrature")
    if prior is not None:
        jump = [peak(grid - prior[0]), abs(energy - prior[1]), peak(rg[-64:] - prior[2])]
        require(max(jump) <= 1e-10, ("discontinuous retained edit", jump))
    else:
        jump = None
    record = dict(fresh_volume=current, retained_volume=errors(rg - reference),
                  retained_fresh=errors(rg - fg), edit_jump=jump,
                  retained_peak=[float(np.max(np.linalg.norm(e, axis=1)))
                                 for e in ((rg - reference)[:-64], (rg - reference)[-64:])],
                  row_nnz=int(np.count_nonzero(retained)),
                  widest_row=int(np.max(np.count_nonzero(retained, axis=1))))
    return record, (grid, energy, rg[-64:].copy()), rg


def summarize(records):
    summary = {}
    for key in LEVELS:
        levels = [r["levels"][key] for r in records]
        norms = ("fresh_volume", "retained_volume", "retained_fresh")
        if key != "centroid":
            norms += ("retained_previous",)
        rms = {name: np.sqrt(np.mean(np.square([x[name] for x in levels]), axis=0)).tolist()
               for name in norms}
        summary[key] = dict(rms=rms,
                            peak_owner=np.max([x["retained_peak"] for x in levels], axis=0).tolist(),
                            peak_entries=max(x["row_nnz"] for x in levels),
                            widest_row=max(x["widest_row"] for x in levels))
    return summary


def measure(key):
    raw, archived = trace(key)
    mode, side = key.split("-")
    mesh = Mesh(int(side))
    sources = Donors(64)
    records, previous, prior = [], None, {}
    peaks = {}

    def record_peak(name, value):
        peaks[name] = max(peaks.get(name, 0), int(value))

    for step, (label, frame) in enumerate(frames(raw, mesh, mode)):
        count = len(frame["gas"])
        gas, dm, rows = frame["gas"], frame["dm"], frame["rows"]
        current = Fan(frame)
        edit_error = None
        if label == "START":
            initial, origin = current, centroids(gas)
        elif label == "EDIT":
            edit_error = sources.transfer(previous, frame)
        else:
            sources.drift(previous, frame)
        mass = np.r_[gas[:, 8], dm[:, 0]]
        dark = cic(mesh.n, dm[:, 1:4])
        reference, energy = solve(mesh, rows, dark, mass)
        stored = np.concatenate((gas[:, 19:22], dm[:, 7:10]))
        require(peak(reference - stored) <= 1e-10
                and abs(energy - frame["energy"][0]) <= 1e-10, "analytic volume force or energy")
        record_peak("share_entries", len(sources.share))
        record_peak("share_row_width", np.bincount(sources.owner).max())
        record_peak("donor_map_bytes", sources.nbytes)
        record_peak("retained_geometry_bytes", initial.nbytes)
        record_peak("current_geometry_bytes", current.nbytes)
        record_peak("owner_rows", count)
        record_peak("one_owner_matrix_bytes", rows.nbytes)
        record_peak("retained_points", 256 * len(initial.triangles))
        record_peak("fresh_points", 256 * len(current.triangles))
        levels = {}
        rules = iter(tetra_rules())
        prior_force = None
        for level in LEVELS:
            if level == "centroid":
                fresh = cic(mesh.n, centroids(gas))
                retained = np.zeros_like(fresh)
                scratch = np.empty(mesh.n**3)
                for j, pos in enumerate(origin + sources.shift):
                    sources.add(retained, j, cic(mesh.n, pos[None, :])[0], scratch)
            else:
                rule = next(rules)
                require(len(rule) == int(level), "wrong quadrature level")
                stream = Blocks(mesh.n, rule)
                fresh = stream.rows(current, count)
                retained = stream.rows(initial, count, sources)
                record_peak("stream_bytes", stream.nbytes)
                record_peak("active_points", stream.peak_points)
                record_peak("paired_sampling_bytes", sources.nbytes + initial.nbytes
                            + (current.nbytes if step else 0) + stream.nbytes
                            + fresh.nbytes + retained.nbytes)
                del stream
            if step == 0:
                require(peak(fresh - retained) <= 1e-12, "initial retained geometry mismatch")
            old = prior[level] if label == "EDIT" else None
            expected = archived["frames"][step]["comparison"][level]
            result, prior[level], force = compare(mesh, frame, reference, dark, mass,
                                                  fresh, retained, expected, old)
            if prior_force is not None:
                result["retained_previous"] = errors(force - prior_force)
            prior_force = force
            levels[level] = result
            del fresh, retained
        records.append(dict(step=step, label=label, count=count, edit_mass_error=edit_error,
                            shift_max=peak(sources.shift), share_entries=len(sources.share),
                            fan_roundoff=current.roundoff, levels=levels))
        previous = {"ids": frame["ids"], "gas": gas}
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    peaks["process_rss_bytes"] = int(rss if sys.platform == "darwin" else rss * 1024)
    return dict(case=key, trace=archived["trace"], python=sys.version.split()[0], numpy=np.__version__,
                peak=peaks, summary=summarize(records), frames=records)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    print(json.dumps(measure(parser.parse_args().case), allow_nan=False, separators=(",", ":")))
