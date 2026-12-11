#!/usr/bin/env python3
"""Reproduce the registered #104 comparisons from archived wave catalogs."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from cases import wave_cases


CONTROLS = {"standing-8-fixed", "travelling-8-fixed", "travelling-8-rigid"}


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def real(word):
    return struct.unpack(">d", bytes.fromhex(word.decode()))[0]


def bits(value):
    return struct.pack(">d", value).hex()


def local_intervals(stdout):
    """Keep only sequences that publish a synchronized state."""
    completed, abandoned, active = [], [], []
    with stdout.open("rb") as stream:
        for line in stream:
            if not line.startswith(b"LOCAL_WAVE_EVENT "):
                continue
            _, step, tick, ticks, posts, projections, solves, time, *_ = line.split()
            tick, ticks = int(tick), int(ticks)
            time = real(time)
            if active and (tick <= active[-1]["tick"] or time <= active[-1]["time"]):
                abandoned.append(active)
                active = []
            active.append(dict(step=int(step), tick=tick, ticks=ticks, time=time,
                               posts=int(posts), projections=int(projections), solves=int(solves)))
            if tick == ticks:
                spacing = active[0]["tick"]
                if [e["tick"] for e in active] != list(range(spacing, ticks+1, spacing)):
                    raise ValueError(f"{stdout} has a discontinuous accepted event grid")
                completed.append(active)
                active = []
    if active or not completed:
        raise ValueError(f"{stdout} has an incomplete clock")
    return completed, abandoned


def replay_targets(stdout, subdivision):
    intervals, _ = local_intervals(stdout)
    last = 0.
    for interval in intervals:
        # A mixed clock alternates midpoint and finest closing events.
        for event in interval if len(interval) == 1 else interval[1::2]:
            next_time = event["time"]
            for j in range(1, subdivision):
                yield bits(last + (next_time - last)*j/subdivision)
            yield bits(next_time)
            last = next_time


def run(binary, job, output, archive, environment, clock=None):
    directory = (output / job["name"]).resolve()
    if directory.exists():
        old = json.loads((directory / "execution.json").read_bytes()) if (
            directory / "execution.json").exists() else None
        if old is not None:
            return old["status"]
        # A stopped run is distinct from a new attempt. Preserve its traces.
        index = 1
        while directory.with_name(f"{directory.name}.stopped-{index}").exists():
            index += 1
        directory.rename(directory.with_name(f"{directory.name}.stopped-{index}"))
    directory.mkdir()
    archived = archive / job["pair"] / "outputs/case-results.json"
    expected = json.loads(archived.read_bytes())["case"]["catalog_sha256"]
    catalog = (archive / job["pair"] / "catalog.txt").read_bytes()
    (directory / "catalog.txt").write_bytes(catalog)
    if sha(directory / "catalog.txt") != expected:
        raise ValueError(f"{archived} catalog differs from the original case")
    threads = 4
    environment = dict(environment, MHD104_TRACE="1")
    if clock is not None:
        (directory / "clock.txt").write_text("\n".join(clock) + "\n")
        environment["MHD104_REPLAY"] = "clock.txt"
    argv = [arg.replace("{threads}", str(threads)) for arg in job["argv"]]
    start = time.monotonic()
    stdout, stderr = directory / "evolution.stdout", directory / "evolution.stderr"
    with stdout.open("wb") as out, stderr.open("wb") as err:
        code = subprocess.run([binary, *argv], stdout=out, stderr=err, cwd=directory,
                              env=dict(os.environ, RAYON_NUM_THREADS=str(threads),
                                       **environment)).returncode
    result = dict(argv=argv, env=environment, status=code, seconds=time.monotonic()-start,
                  stdout=sha(stdout), stderr=sha(stderr), catalog_sha256=expected)
    if clock is not None:
        result["clock_sha256"] = sha(directory / "clock.txt")
    (directory / "execution.json").write_text(json.dumps(result, indent=2) + "\n")
    print(f"{job['name']} {code} {result['seconds']:.2f}s", flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    binary, archive, output = (p.resolve() for p in (args.binary, args.archive, args.output))
    output.mkdir(exist_ok=args.resume)
    provenance = dict(solver_source="9770fd0026f13a4cb0cd923393d84e96bdf275f3",
                      patch_sha256=sha(HERE / "diagnostics.patch"), binary_sha256=sha(binary),
                      platform=platform.platform(), case_threads=4, simultaneous_cases=args.jobs)
    receipt = output / "build.json"
    if receipt.exists():
        if json.loads(receipt.read_bytes()) != provenance:
            raise ValueError("resume binary, patch, host, or thread configuration changed")
    else:
        receipt.write_text(json.dumps(provenance, indent=2) + "\n")

    def task(case):
        source = case["name"]
        family = case["pair"].removeprefix("wave-")
        original = dict(case, pair=source)
        if run(binary, original, output, archive, {}):
            raise RuntimeError(f"{source} did not complete")
        if case["variant"] == "global":
            for denom in (4096, 8192):
                fine = dict(original, name=f"fine-{family}-{denom}")
                if run(binary, fine, output, archive, {"MHD104_GLOBAL_DENOM": str(denom)}):
                    raise RuntimeError(f"{fine['name']} did not complete")
        if case["variant"] == "0" and family in CONTROLS:
            for denom in (2048, 4096):
                for mode in ("mixed", "uniform"):
                    control = dict(original, name=f"{mode}-{family}-{denom}")
                    env = {"MHD104_LOCAL_DENOM": str(denom)}
                    if mode == "uniform":
                        env["MHD104_UNIFORM_MIDPOINT"] = "1"
                    if run(binary, control, output, archive, env):
                        raise RuntimeError(f"{control['name']} did not complete")

    cases = list(wave_cases())
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(task, cases))

        def replay(pair):
            family = pair.removeprefix("wave-")
            ref = next(c for c in cases if c["name"] == pair + "-global")
            for subdivision in (1, 2):
                statuses = []
                for level in ("0", "2"):
                    clock = list(replay_targets(output / (pair + "-" + level)
                                                / "evolution.stdout", subdivision))
                    record = dict(ref, name=f"replay-{family}-{level}-{subdivision}",
                                  pair=ref["name"])
                    statuses.append(run(binary, record, output, archive, {}, clock))
                if not any(statuses):
                    return
            raise RuntimeError(f"{pair} rejected even on the subdivided replay clock")

        list(pool.map(replay, dict.fromkeys(case["pair"] for case in cases)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
