"""Verify and reassemble a complete C03 checkpoint chain for the endpoint readers."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile

from review_evolution import RawLines
from review_initial import number, require
from stitch_residual_segments import HEX_SHA256


FIXTURE_END = {"periodic-blast-v1": 0.02, "periodic-orszag-tang-v1": 1.0}
MOTIONS = ("fixed", "rigid", "separable")
CHECKPOINT_SCHEMA = b"openmhd-c03-cartesian-segment-v1"
CHECKPOINT_HEADER = struct.Struct("<16sQQ")
CHECKPOINT_VERSION = 0x4D32_4333_0000_0001


def receipt(stderr):
    rows = stderr.splitlines()
    require(len(rows) == 1 and stderr.endswith(b"\n"), "one complete native C03 receipt")
    row = rows[0].split()
    require(len(row) == 8 and row[0] == b"C03_CHECKPOINT", "native C03 checkpoint record")
    _, first, last, finished, time, size, digest, parent = row
    require(finished in (b"0", b"1") and HEX_SHA256.fullmatch(digest)
            and (parent == b"-" or HEX_SHA256.fullmatch(parent)), "canonical C03 checkpoint identity")
    first, last, size = map(int, (first, last, size))
    require(0 <= first < last and size > 0, "positive C03 segment range and checkpoint length")
    return dict(first=first, last=last, finished=finished == b"1", time=number(time),
                size=size, digest=digest.decode("ascii"), parent=parent.decode("ascii"))


def checkpoint_case(case):
    """Encode the case fields in the order used by the native checkpoint writer."""
    fixture = case["fixture"].encode("ascii")
    motion = case["motion"].encode("ascii")
    schema = struct.pack("<Q", len(CHECKPOINT_SCHEMA)) + CHECKPOINT_SCHEMA
    key = hashlib.sha256(schema)
    key.update(struct.pack("<Q", len(fixture)) + fixture)
    key.update(struct.pack("<QQ", case["n"], len(motion)) + motion)
    key.update(struct.pack("<dQ?", case["end"], case["cap_count"], case["audit"]))
    return schema + struct.pack("<Q", key.digest_size) + key.digest()


def check_checkpoint(path, marker, metadata, program):
    expected = metadata + struct.pack("<Qd", marker["last"], marker["time"])
    prefix_size = 8 + len(expected) + 15 * 8
    with path.open("rb") as stream:
        header = stream.read(CHECKPOINT_HEADER.size)
        require(len(header) == CHECKPOINT_HEADER.size, "complete C03 restart envelope")
        magic, version, size = CHECKPOINT_HEADER.unpack(header)
        require(magic == b"OPENMHD-RESTART\0" and version == CHECKPOINT_VERSION
                and marker["size"] == size + CHECKPOINT_HEADER.size + 32
                and size >= prefix_size + 80, "C03 restart envelope and receipt length")
        identities = stream.read(80)
        require(len(identities) == 80, "C03 restart source and executable fingerprints")
        source_size, source, executable_size, executable = struct.unpack("<Q32sQ32s", identities)
        require(source_size == executable_size == 32 and executable.hex() == program,
                "checkpoint uses the registered executable")
        prefix = stream.read(prefix_size)
        require(len(prefix) == prefix_size and prefix.startswith(struct.pack("<Q", len(expected)) + expected)
                and prefix[-8:] == struct.pack("<d", marker["time"]), "checkpoint case, ordinal and actual time")
        digest = hashlib.sha256(header + identities + prefix)
        remaining = size - len(identities) - len(prefix)
        while remaining:
            body = stream.read(min(remaining, 1024 * 1024))
            require(body, "truncated C03 checkpoint payload")
            digest.update(body)
            remaining -= len(body)
        trailer = stream.read(32)
        require(trailer == digest.digest() and not stream.read(1), "C03 checkpoint seal")
        digest.update(trailer)
        require(digest.hexdigest() == marker["digest"], "checkpoint hash differs from native receipt")
    return source.hex()


def read_stage(take, case, step, label, time, cap):
    row = take().split()
    require(len(row) == 23 and row[:3] == [b"STAGE", str(step).encode(), label],
            "ordered C03 predictor and corrector stages")
    iterations, auxiliary, exchanges = map(int, row[3:6])
    start, stop, dt, cfl, residual, gcl, sweep, rho, pressure, *_ = map(number, row[6:])
    require(time == start and time < stop <= case["end"] and stop == time + dt
            and 0 < dt == min(cap, cfl, case["end"] - time), "contiguous C03 stage clock and CFL limit")
    require(iterations >= 0 and auxiliary >= 0 and exchanges > 0 and min(residual, gcl, sweep) >= 0
            and min(rho, pressure) > 0, "C03 stage diagnostics and gas positivity")
    if case["audit"]:
        for tag, count in ((b"EXCHANGE", exchanges), (b"STAGE_CELL", case["n"] ** 3)):
            for _ in range(count):
                row = take().split()
                require(len(row) == 14 and row[0] == tag, "complete C03 face and cell audit records")
    return start, stop, dt, cfl


def read_snapshot(take, cells, step, time):
    row = take().split()
    require(len(row) == 5 and row[:3] == [b"C03_SNAPSHOT", str(step).encode(), str(cells).encode()]
            and int(row[3]) > 0 and number(row[4]) == time, "C03 terminal snapshot identity")
    polygons = 2 * int(row[3])
    counts = Counter()
    for _ in range(cells + polygons):
        row = take().split()
        require(row and ((row[0] == b"CELL" and len(row) == 29)
                         or (row[0] == b"POLYGON" and len(row) >= 18
                             and len(row) == 9 + 3 * int(row[8]))), "complete C03 endpoint records")
        counts[row[0]] += 1
    require(counts == {b"CELL": cells, b"POLYGON": polygons}
            and take().split() == [b"END_SNAPSHOT", str(step).encode()], "closed C03 endpoint inventory")


def read_segment(take, case, marker, time):
    cap = case["end"] / case["cap_count"]
    if marker["first"] == 0:
        profile = "face-audit" if case["audit"] else "evolution"
        header = f"openmhd-c03-cartesian-{profile}-v1 {case['fixture']} {case['n']} "
        header += f"{case['threads']} {case['motion']} {case['cap_count']}"
        require(take() == header.encode("ascii") + b"\n", "registered C03 trace header")
        row = take().split()
        require(len(row) == 16 and row[0] == b"EVOLUTION"
                and list(map(number, row[1:]))[:2] == [case["end"], cap], "C03 endpoint and timestep cap")
    for step in range(marker["first"] + 1, marker["last"] + 1):
        predictor = read_stage(take, case, step, b"predictor", time, cap)
        corrector = read_stage(take, case, step, b"corrector", time, cap)
        require(predictor == corrector, "paired C03 stages use the same clock")
        time = corrector[1]
    require(time == marker["time"] and (time == case["end"]) is marker["finished"],
            "exact C03 segment endpoint")
    if marker["finished"]:
        read_snapshot(take, case["n"] ** 3, marker["last"], time)
    return time


def stitch(case, parts, output):
    require(set(case) == {"fixture", "n", "threads", "motion", "end", "cap_count", "audit", "program_sha256"}
            and case["fixture"] in FIXTURE_END and case["motion"] in MOTIONS
            and type(case["n"]) is int and case["n"] in (8, 16, 32, 64)
            and type(case["threads"]) is int and case["threads"] > 0
            and type(case["end"]) in (int, float) and 0 < case["end"] <= FIXTURE_END[case["fixture"]]
            and type(case["cap_count"]) is int and 0 < case["cap_count"] < 2**32
            and case["end"] / case["cap_count"] > 0 and type(case["audit"]) is bool
            and HEX_SHA256.fullmatch(case["program_sha256"].encode("ascii")), "registered C03 evolution case")
    require(parts and all(len(triple) == 3 for triple in parts)
            and len({path.resolve(strict=True) for triple in parts for path in triple}) == 3 * len(parts),
            "distinct C03 stdout, stderr and checkpoint for each segment")
    require(not (output.exists() or output.is_symlink()), "C03 trace destination already exists")
    metadata = checkpoint_case(case)
    start, time, parent = 0, 0., "-"
    source = None
    digest, counts, size, proofs = hashlib.sha256(), Counter(), 0, []
    with NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".partial") as combined:
        for index, (stdout, stderr, state) in enumerate(parts):
            marker = receipt(stderr.read_bytes())
            complete = index == len(parts) - 1
            require(marker["first"] == start and marker["parent"] == parent
                    and marker["finished"] is complete and time < marker["time"] <= case["end"],
                    "continuous C03 segment order, completion and parent identity")
            fingerprint = check_checkpoint(state, marker, metadata, case["program_sha256"])
            require(source is None or source == fingerprint, "same C03 build fingerprint across segments")
            source = fingerprint
            with stdout.open("rb") as stream:
                raw = RawLines(stream)

                def take():
                    line = raw.line()
                    require(line, "missing C03 native trace record")
                    combined.write(line)
                    digest.update(line)
                    return line

                time = read_segment(take, case, marker, time)
                require(not raw.line(), "unexpected C03 record after segment boundary")
                proofs.append(dict(**marker, stdout_bytes=raw.size, stdout_sha256=raw.hash.hexdigest(),
                                   counts=dict(raw.counts)))
                counts.update(raw.counts)
                size += raw.size
            start, parent = marker["last"], marker["digest"]
        combined.flush()
        os.fsync(combined.fileno())
        os.link(combined.name, output)
    return dict(schema="openmhd-c03-stitched-cartesian-v1", case=case, build_sha256=source,
                accepted_steps=start, final_time=time, final_checkpoint_sha256=parent,
                segments=proofs, counts=dict(counts), bytes=size, sha256=digest.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("parts", nargs="+", type=Path)
    args = parser.parse_args()
    require(len(args.parts) % 3 == 0, "supply each ordered segment as stdout stderr checkpoint")
    triples = [tuple(args.parts[i:i+3]) for i in range(0, len(args.parts), 3)]
    print(json.dumps(stitch(json.loads(args.case.read_bytes()), triples, args.output), sort_keys=True,
                     allow_nan=False))
