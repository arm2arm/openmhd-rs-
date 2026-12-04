"""Reassemble an accepted residual-wave checkpoint chain for the physical reader."""

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re

from oblique_wave import END
from review_evolution import RawLines, header, read_stage, snapshot_header
from review_initial import number, require


HEX_SHA256 = re.compile(rb"[0-9a-f]{64}")
PROFILE = "compact-cell-averages-residual-correction-v1"


def receipt(stderr):
    rows = [line.split() for line in stderr.splitlines() if line.startswith(b"C02_SEGMENT ")]
    require(len(rows) == 1 and len(rows[0]) == 8, "one complete native segment receipt")
    _, first, last, finished, size, digest, parent, time = rows[0]
    require(finished in (b"0", b"1") and HEX_SHA256.fullmatch(digest)
            and (parent == b"-" or HEX_SHA256.fullmatch(parent)), "canonical segment identity")
    start, stop, length = map(int, (first, last, size))
    require(0 <= start < stop and length > 0, "positive accepted segment and checkpoint length")
    return dict(first=start, last=stop, finished=finished == b"1", size=length,
                digest=digest.decode("ascii"), parent=parent.decode("ascii"), time=number(time))


def check_checkpoint(path, measured):
    digest = hashlib.sha256()
    length = 0
    with path.open("rb") as stream:
        for body in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(body)
            length += len(body)
    require(length == measured["size"] and digest.hexdigest() == measured["digest"],
            "segment checkpoint bytes differ from the native receipt")


def copy_snapshot(take, step, cells, time):
    faces = snapshot_header(take(), step, cells, time)
    counts = Counter()
    for _ in range(cells + 2 * faces):
        counts[take().partition(b" ")[0]] += 1
    require(counts == {b"CELL": cells, b"POLYGON": 2 * faces}
            and take().split() == [b"END_SNAPSHOT", str(step).encode()], "closed endpoint snapshot")


def read_segment(take, case, marker, time):
    """Validate the native clock and any snapshots in one segment."""
    cap = END / case["cap_count"]
    if marker["first"] == 0:
        header(take(), case, int(case["wave"] == "standing"))
        copy_snapshot(take, 0, case["n"] ** 3, 0.)
    for step in range(marker["first"] + 1, marker["last"] + 1):
        a = read_stage(take().split(), step, b"predictor", time, cap, END)
        b = read_stage(take().split(), step, b"corrector", time, cap, END)
        require(a[:4] == b[:4], "both Heun stages describe the same accepted step")
        fallback = take().split()
        require(len(fallback) == 4 and fallback[:2] == [b"FACE_RECONSTRUCTION", str(step).encode()]
                and all(int(v) >= 0 for v in fallback[2:]), "complete face reconstruction counts")
        time = b[1]
    require(time == marker["time"] and (time == END) is marker["finished"], "exact accepted segment endpoint")
    if marker["finished"]:
        copy_snapshot(take, marker["last"], case["n"] ** 3, time)
    return time


def stitch(case, parts, output):
    require(case["face_reconstruction"] == PROFILE and case.get("boost") is None
            and case["wave"] in ("standing", "travelling") and case["cap_count"] > 0,
            "registered compact residual wave profile")
    require(parts and len({path for triple in parts for path in triple}) == 3 * len(parts),
            "distinct trace, stderr and checkpoint for every segment")
    tmp = output.with_name(output.name + ".partial")
    start, time, parent = 0, 0., "-"
    dig = hashlib.sha256()
    counts = Counter()
    size = 0
    proofs = []
    with tmp.open("xb") as combined:
        for index, (stdout, stderr, state) in enumerate(parts):
            marker = receipt(stderr.read_bytes())
            complete = index == len(parts) - 1
            require(marker["first"] == start and marker["parent"] == parent
                    and marker["finished"] is complete and time < marker["time"] <= END,
                    "continuous ordered segment and parent checkpoint")
            check_checkpoint(state, marker)
            with stdout.open("rb") as stream:
                raw = RawLines(stream)

                def take():
                    line = raw.line()
                    require(line, "missing native segment record")
                    combined.write(line)
                    dig.update(line)
                    return line

                time = read_segment(take, case, marker, time)
                require(not raw.line(), "unexpected record after segment boundary")
                proofs.append(dict(**marker, stdout_sha256=raw.hash.hexdigest(), stdout_bytes=raw.size,
                                   counts=dict(raw.counts)))
                counts.update(raw.counts)
                size += raw.size
            start, parent = marker["last"], marker["digest"]
        combined.flush()
        os.fsync(combined.fileno())
    os.link(tmp, output)
    tmp.unlink()
    return dict(part_count=len(parts), segments=proofs, accepted_steps=start, final_time=time,
                final_checkpoint=parent, counts=dict(counts), bytes=size, sha256=dig.hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("parts", nargs="+", type=Path)
    args = parser.parse_args()
    require(len(args.parts) % 3 == 0, "supply each ordered segment as stdout stderr checkpoint")
    triples = [tuple(args.parts[i:i+3]) for i in range(0, len(args.parts), 3)]
    print(json.dumps(stitch(json.loads(args.case.read_bytes()), triples, args.output), sort_keys=True))
