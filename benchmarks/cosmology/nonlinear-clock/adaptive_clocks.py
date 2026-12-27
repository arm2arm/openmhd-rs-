"""Replay C1 compact clocks only. Particle arrays and physical comparisons are outside this audit."""

import argparse
import csv
import gzip
from hashlib import sha256
import io
from itertools import groupby
import json
import math
import re

import adaptive_run as a
from adaptive_run import require


LAUNCH = "264fe13a2447411eed755a75a00dfa3eaf7612d3c3823301f44d61b381223743"
COMPACT = ("configuration.txt", "snapshots.csv", "block_timesteps.csv")
NATIVE = {*COMPACT, *(f"particles-{i:04}.csv" for i in range(4))}
EPOCHS = [a.START, *a.EPOCHS]


def read_native(folder, files):
    output = {}
    for name in COMPACT:
        raw = gzip.decompress((folder / (name + ".gz")).read_bytes())
        require(sha256(raw).hexdigest() == files[name], f"{folder.name}: changed {name}")
        output[name] = raw.decode("ascii")
    return output


def progress(raw, key, expected_hash):
    """The driver emits one JSON line, with the original terminal LF included in its hash."""
    require(sha256(raw).hexdigest() == expected_hash, f"{key}: changed stdout")
    row = json.loads(raw)
    require(raw == (json.dumps(row, sort_keys=True, allow_nan=False) + "\n").encode()
            and set(row) == {"binary", "case", "clock", "command", "early", "epochs", "files",
                             "initial", "momentum_error", "packet", "steps"}
            and row["case"] == key and row["early"] is False
            and row["binary"] == a.SOLVER and row["initial"] == a.SOURCE
            and row["command"] == a.arguments(key), f"{key}: wrong native invocation")
    files = row["files"]
    require(set(files) == NATIVE and files["particles-0000.csv"] == a.INITIAL
            and all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h)
                    for h in [row["packet"], *files.values()]), f"{key}: native digest inventory")
    counts = [0, *a.expected_counts(a.CASES[key][1], False)]
    require(row["epochs"] == EPOCHS and row["steps"] == counts
            and all(type(n) is int for n in row["steps"]), f"{key}: wrong synchronization")
    reported = row["momentum_error"]
    require(isinstance(reported, list) and len(reported) == len(EPOCHS) and reported[0] == 0.
            and all(type(x) is float and 0 <= x < 1e-10 for x in reported),
            f"{key}: inconsistent reported momentum")
    return row


def intervals(text, counts, size=a.SIZE):
    """Summarize already audited PM blocks. Bin populations are held for the opening interval."""
    data = csv.DictReader(io.StringIO(text))
    blocks = groupby(data, lambda r: int(r["step"]))
    epochs = []
    for first, last in zip(counts, counts[1:]):
        population, pairs, exposure = [0]*13, [0]*13, [0.]*13
        high = mixed = pm = subdivisions = 0
        onset = None
        for expected in range(first+1, last+1):
            step, block = next(blocks, (None, None))
            require(step == expected, "epoch step inventory")
            rows = list(block)
            opening, end = float(rows[0]["scale_start"]), float(rows[0]["scale_end"])
            if step == first+1:
                begin = opening
            width = math.log(end/opening)
            high = max(high, len(rows)-1)
            pm += int(rows[0]["mesh_evaluations"])
            subdivisions += int(rows[0]["finest_intervals"])
            final = [0]*13
            for i, row in enumerate(rows):
                final[i] = int(row["particles"])
                population[i] += final[i]
                exposure[i] += final[i]*width
                pairs[i] += int(row["pair_kicks"])
            if sum(n > 0 for n in final) > 1:
                mixed += 1
                if onset is None:
                    onset = dict(step=step, scale_start=opening, scale_end=end)
        duration = math.log(end/begin)
        require(sum(population) == size*(last-first), "epoch particle-step inventory")
        epochs.append(dict(scale_start=begin, scale_end=end, delta_log_a=duration,
                           step_start=first, step_end=last, steps=last-first, pm_evaluations=pm,
                           finest_intervals=subdivisions, highest_bin=high,
                           mixed_steps=mixed, first_mixed=onset, particle_steps_per_bin=population,
                           last_interval_particles_per_bin=final,
                           particle_log_a_fraction_per_bin=[v/(size*duration) for v in exposure],
                           pair_kicks_per_bin=pairs, total_pair_kicks=sum(pairs)))
    require(next(blocks, None) is None, "additional epoch steps")
    return epochs


def replay(key, row, data):
    a.check_config(data["configuration.txt"], key)
    index = csv.reader(io.StringIO(data["snapshots.csv"]))
    require(next(index, None) == ["snapshot", "scale_factor", "redshift", "step"], "index columns")
    for i, (scale, step) in enumerate(zip(EPOCHS, row["steps"])):
        fields = next(index, [])
        require(len(fields) == 4 and int(fields[0]) == i and float(fields[1]) == scale
                and abs(float(fields[2]) - (1/scale-1)) < 1e-12 and int(fields[3]) == step,
                f"{key}: wrong snapshot {i}")
    require(next(index, None) is None, f"{key}: extra snapshot")
    text = data["block_timesteps.csv"]
    clock = a.audit_clock(io.StringIO(text), a.CASES[key][1], False)
    require(json.dumps(clock, sort_keys=True) == json.dumps(row["clock"], sort_keys=True),
            f"{key}: clock disagrees with stdout")
    epochs = intervals(text, row["steps"])
    first = next(e["first_mixed"] for e in epochs if e["first_mixed"] is not None)
    require(first["step"] == clock["first_mixed"]
            and max(e["highest_bin"] for e in epochs) == clock["highest_bin"]
            and all(sum(e[k] for e in epochs) == clock[k]
                    for k in ("pm_evaluations", "mixed_steps", "steps", "total_pair_kicks"))
            and all([sum(values) for values in zip(*(e[k] for e in epochs))] == clock[total]
                    for k, total in (("particle_steps_per_bin", "particles_per_bin"),
                                     ("pair_kicks_per_bin", "pair_kicks_per_bin"))),
            f"{key}: inconsistent epoch totals")
    return dict(clock=clock, first_mixed_interval=first, intervals=epochs,
                momentum_error_reported_only=row["momentum_error"])


def identity(key, job, verified, full=None):
    """Match the collector's saved receipt to the launch, then to the full release if available."""
    expected = {k: v for k, v in job.items() if k not in ("started_utc", "early_workflow")}
    require(set(verified) == set(expected) | {"start", "end", "resources", "output_sha256"}
            and all(verified[k] == v for k, v in expected.items())
            and job["name"] == f"om26-adpf26-{key}.1"
            and job["args"] == ["python3", "-B", "adaptive_run.py", key]
            and job["threads"] == job["cpu"] == 8 and job["memory"] == "20Gi",
            f"{key}: receipt and launch differ")
    if full is not None:
        require(all(full[k] == v for k, v in verified.items()), f"{key}: full receipt differs")
    return verified["output_sha256"]


def review(case=None):
    import adaptive_packets as packets

    root = packets.STORE
    require(a.digest(root/"launch.json") == LAUNCH, "changed launch record")
    jobs = packets.launches(packets.receipts(True))
    released = None
    if case is None:
        released = packets.receipts(False)
        manifest = json.loads((root/"full"/"provenance.json").read_bytes())["runs"]
        require(set(released) == set(a.CASES)
                and {p.name for p in (root/"clocks").iterdir() if p.is_dir()} == set(a.CASES),
                "incomplete or unexpected compact history inventory")
    results = {}
    for key in ([case] if case else a.CASES):
        folder = root/"clocks"/key
        verified = json.loads((folder/"verified.json").read_bytes())
        output = identity(key, jobs[key], verified, manifest[key] if released is not None else None)
        row = progress((folder/"progress.json").read_bytes(), key, output)
        if released is not None:
            require(released[key] == (verified["name"], row), f"{key}: changed released stdout")
        results[key] = dict(workflow=verified["name"], output_sha256=output,
                            packet_sha256_reported_only=row["packet"],
                            compact_sha256={k: row["files"][k] for k in COMPACT},
                            **replay(key, row, read_native(folder, row["files"])))
    return dict(schema="openmhd-c1-matched-adaptive-clocks-v1", launch_sha256=LAUNCH,
                coverage="partial" if case else "all", full_receipts_checked=released is not None,
                scope="Clock, configuration and snapshot index only. No particle or comparison replay.",
                unreviewed_cases=sorted(set(a.CASES)-results.keys()), epochs=EPOCHS, cases=results)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", choices=a.CASES, help="review just this case against the collector receipt")
    print(json.dumps(review(cli.parse_args().case), sort_keys=True, indent=2, allow_nan=False))
