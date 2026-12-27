#!/usr/bin/env python3
"""Replay the fixed inclined tube profiles, the archived crossing and Figure 15."""
import argparse
import gzip
from hashlib import sha256
import io
import json
import math
from pathlib import Path
import re
import sys
import zlib

TUBE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TUBE))
import check as tube
from check import require


PROFILES = ("drift", "resolved", "cold", "compact", "linear", "screened")
LENGTHS = (64, 512)
PAIRS = 3*tube.COUNT
TOL = 1e-11
FIXED = "610d7564a9a9b226fea681f90bc759fc8195d9cda74c66757dc35ea926635969"
FIGURE = "933ee742fda5361be1a2cd2fb1b7b9d2a1dc312b3dd573f54b5ec8e6121c9b28"
PANELS = ("energy_over_initial", "mean_abs_axial_over_initial_rms")


def unique(pairs):
    row = dict(pairs)
    require(len(row) == len(pairs), "duplicate manifest key")
    return row


def pinned(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"wrong archive bytes {path.name}")
    return raw


def receipt(directory, profile, steps, run, binary):
    key = f"{profile}-{steps}"
    args = ["timeout", "5400", "./solver", "faces", profile, str(steps), "4"]
    require(run["args"] == args and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 4 and run["memory"] == "8Gi"
            and run["return_code"] == 0 and run["compression"] == "gzip"
            and run["trailing_lfs_removed"] in (0, 1), "command or resource request "+key)
    arch, cores, _, memory = run["resources"]
    require(arch == "x86_64" and int(cores) > 0 and memory == "8589934592",
            "observed resources "+key)
    packed = pinned(directory/(key+".txt.gz"), run["archived_sha256"])
    raw = gzip.decompress(packed)
    require(sha256(raw+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
            "uncompressed output hash "+key)
    return raw


def prefix(raw):
    """Hash the native bytes of frames 0 and 64 and every intervening S/J line."""
    stream = io.BytesIO(raw)
    stream.readline()  # run length is part of the header
    digest = sha256()
    for _ in range(2*(tube.COUNT+1) + 4*64):
        line = stream.readline()
        require(line.endswith(b"\n"), "truncated short prefix")
        digest.update(line)
    return digest.hexdigest()


def original(through):
    """Read only the required part of the authenticated 1024-step fixed stream."""
    raw = pinned(TUBE/"crossing"/"fixed.txt.gz", FIXED)
    with gzip.open(io.BytesIO(raw), "rt", encoding="ascii") as stream:
        dt, = tube.record(stream, ["INCLINED_TUBE_V1", "fixed", "16", "1024"], 1)
        require(dt == tube.DT, "legacy clock")
        frames, stages = {0: tube.frame(stream, "fixed", 0)}, {}
        for i in range(1, through+1):
            for stage in range(2):
                stages[i, stage] = tube.record(stream, ["S", str(i), str(stage)], 5)
            if i % 64 == 0:
                frames[i] = tube.frame(stream, "fixed", i)
    return frames, stages


def weight(jump):
    return max(0., min(1., 2-32*jump))


def jumps(rows):
    """Form all positive-axis neighbours from owner indices, including the seams."""
    require(len(rows) == tube.COUNT, "jump owner inventory")
    q = [(r[4]/r[3], r[18], tuple(p/r[4] for p in r[5:8]), r[12:15]) for r in rows]
    largest, reduced = 0., 0
    for i, (rho, p, v, b) in enumerate(q):
        x, y, z = tube.position(i)
        for j in (tube.index(x+1, y, z), tube.index(x, y+1, z), tube.index(x, y, z+1)):
            density, pressure, u, field = q[j]
            r0, p0 = min(rho, density), min(p, pressure)
            dv = max(abs(a-c) for a, c in zip(v, u))
            db = max(abs(a-c) for a, c in zip(b, field))
            value = max(abs(rho-density)/r0, abs(p-pressure)/p0,
                        dv*math.sqrt(r0/p0), db/math.sqrt(p0))
            largest = max(largest, value)
            reduced += weight(value) < 1.
    return largest, weight(largest), reduced


def jump_record(stream, i, stage, saved=None):
    parts = stream.readline().split()
    require(len(parts) == 7 and parts[:3] == ["J", str(i), str(stage)]
            and all(re.fullmatch("[0-9]+", x) for x in parts[5:]), "invalid J record")
    jump, low = map(float, parts[3:5])
    count, fallback = map(int, parts[5:])
    require(math.isfinite(jump) and jump >= 0 and 0 <= low <= 1
            and abs(weight(jump)-low) <= TOL and 0 <= count <= PAIRS
            and (count > 0) == (weight(jump) < 1.) and 0 <= fallback <= PAIRS,
            f"inconsistent jump, weight or count at {i}/{stage}")
    if saved is not None:
        a, b, c = saved
        require(abs(jump-a) <= TOL and abs(low-b) <= TOL and count == c,
                f"jump disagrees with saved start of step {i}")
    return jump, low, count, fallback


def previous(i, step):
    require(0 <= step <= 512 and step % 64 == 0, "nonintegral cyclic shift")
    x, y, z = tube.position(i)
    d = step//64
    return tube.index(x-d, y-d, z-2*d)


def readings(sample, figure):
    """Measured minus printed value. The interval reflects stroke width only."""
    result = {}
    for panel in PANELS:
        matches = [r for r in figure[panel]["readings"] if r["time"] == sample["time"]]
        require(len(matches) == 1, "missing or ambiguous Figure 15 reading")
        ref, = matches
        lo, hi = ref["reading_range"]
        value = sample[panel]
        result[panel] = dict(measured=value, estimate=ref["estimate"], reading_range=[lo, hi],
                             difference=value-ref["estimate"], difference_range=[value-hi, value-lo])
    return result


def gates(history, stages):
    density, pressure, mean, gcl, residual = zip(*stages)
    criteria = {
        "budget": max(r["budget"] for r in history) <= 1e-10,
        "sampled mean": max(r["mean_over_scale"] for r in history) <= 1e-9,
        "positivity": min(density) > 0 and min(pressure) > 0,
        "mean field": min(mean) >= 0 and max(mean) <= 1e-9,
        "geometric conservation": min(gcl) >= 0 and max(gcl) <= 1e-12,
        "projection": min(residual) >= 0 and max(residual) <= 1e-9,
    }
    return [k for k, ok in criteria.items() if not ok], dict(
        count=len(stages), min_density=min(density), min_pressure=min(pressure),
        max_mean=max(mean), max_gcl=max(gcl), max_projection=max(residual))


def read_case(raw, profile, steps, legacy, figure):
    stream = io.TextIOWrapper(io.BytesIO(raw), encoding="ascii")
    dt, = tube.record(stream, ["INCLINED_FACES_V1", profile, "16", str(steps)], 1)
    require(dt == tube.DT, "wrong clock")
    frames, old_stages = legacy
    first = tube.frame(stream, "fixed", 0)
    initial = tube.totals(first)
    b2 = math.fsum(b*b for q in first for b in q[12:15])/tube.COUNT
    continuum = tube.FIELD**2*math.pi*0.3**2*math.sqrt(5)/2
    history, stages, diagnostics, checks = [], [], [], []
    max_stage = max_cell = 0.
    seed_error = max(abs(a-b) for x, y in zip(first, frames[0]) for a, b in zip(x, y))
    for step in range(steps+1):
        if step:
            for stage in range(2):
                row = tube.record(stream, ["S", str(step), str(stage)], 5)
                stages.append(row)
                if profile == "drift":
                    max_stage = max(max_stage, max(abs(x-y) for x, y in zip(row, old_stages[step, stage])))
                saved = stage == 0 and (step-1) % 64 == 0
                entry = jump_record(stream, step, stage, expected if saved else None)
                diagnostics.append(entry)
                if saved:
                    checks.append(dict(step=step, max_jump=entry[0], min_weight=entry[1], reduced=entry[2],
                                       jump_error=entry[0]-expected[0], weight_error=entry[1]-expected[1]))
            if step % 64:
                continue
        rows = tube.frame(stream, "fixed", step) if step else first
        if step < steps:
            expected = jumps(rows)
        if profile == "drift":
            diff = max(abs(a-b) for x, y in zip(rows, frames[step]) for a, b in zip(x, y))
            max_cell = max(max_cell, diff)
        cyclic = math.fsum(math.dist(q[12:15], first[previous(i, step)][12:15])
                           for i, q in enumerate(rows))/(tube.COUNT*tube.FIELD)
        sample = dict(**tube.measures(rows, initial, step), **tube.magnetic(rows, b2),
                      translated_initial_vector_l1_over_scale=cyclic)
        if step in (64, 256, 512):
            sample["figure15"] = readings(sample, figure)
        history.append(sample)
    tube.record(stream, ["END", str(steps)], 0)
    require(not stream.read(), "trailing data")
    failed, stats = gates(history, stages)
    if seed_error > TOL:
        failed.append("archived initial state")
    if profile == "drift":
        stats.update(legacy_stage_max_abs=max_stage, legacy_cell_max_abs=max_cell)
        if max(max_cell, max_stage) > TOL:
            failed.append("archived Drift trajectory")
    jump, low, count, fallback = zip(*diagnostics)
    stats.update(max_scaled_jump=max(jump), min_weight=min(low),
                 sum_reduced=sum(count), max_reduced=max(count),
                 sum_fallbacks=sum(fallback), max_fallbacks=max(fallback),
                 saved_start_checks=checks)
    return dict(history=history, stages=stats, seed_max_abs=seed_error, initial_mean_b2=b2,
                initial_energy_over_continuum=b2/continuum, failed=failed)


def review(directory, through):
    manifest = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = manifest["binaries"]["inclined-tube"]
    require(re.fullmatch("[a-f0-9]{64}", binary) and re.fullmatch("[a-f0-9]{40}", manifest["revision"])
            and manifest["profile"] == "release" and manifest["lto"] == "off"
            and manifest["codegen_units"] == 16, "build identity")
    legacy = original(through)
    figure = json.loads(pinned(TUBE/"figure15.json", FIGURE))
    cases, prefixes = {}, {}
    for steps in LENGTHS:
        if steps > through:
            break
        for profile in PROFILES:
            key = f"{profile}-{steps}"
            run = manifest["runs"][key]
            raw = receipt(directory, profile, steps, run, binary)
            digest = prefix(raw)
            if steps == 64:
                prefixes[profile] = digest
            require(digest == prefixes[profile], "changed 64-step body "+key)
            try:
                result = read_case(raw, profile, steps, legacy, figure)
            except ValueError as exc:
                if str(exc) != "nonpositive primitive":
                    raise
                result = dict(failed=["nonpositive saved primitive"])
            cases[key] = dict(result, prefix_sha256=digest, output_sha256=run["output_sha256"],
                              archived_sha256=run["archived_sha256"], resources=run["resources"])
    failed = {k: v["failed"] for k, v in cases.items() if v["failed"]}
    return dict(through=through, binary=binary, revision=manifest["revision"], cases=cases,
                fixed_sha256=FIXED, figure15_sha256=FIGURE, failed=failed, passed=not failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", required=True, type=int, choices=LENGTHS)
    args = parser.parse_args()
    try:
        report = review(args.rows, args.through)
        print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid tube record: {exc}\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
