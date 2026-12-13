"""Archive common grids and complete clock histories after native endpoint verification."""
import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from compare_vortex import FIXTURE, digest, local_trace, references, remap, require


def export(frame, reference, local, output):
    report = {}
    _, origin, velocity, shared, ct = references(reference, frame, report)
    raw, terminal = local_trace(local, frame)
    grid, coverage = remap(raw, origin, velocity)
    marker = raw.index(b"\nC03_SNAPSHOT ") + 1
    progress = json.loads((local / "progress.json").read_bytes())
    pieces = []
    for row in progress["segments"]:
        path = local / row["name"]
        trace = path.with_suffix(".trace")
        length = trace.stat().st_size
        if row["finished"]:
            length = marker - (len(raw) - length)
        with trace.open("rb") as stream:
            pieces.append(dict(events=stream.read(length).decode("ascii"),
                               log=path.with_suffix(".log").read_text()))
    header = (local / "direct.trace").read_bytes()
    require(header + b"".join(p["events"].encode("ascii") for p in pieces) == raw[:marker],
            "event reconstruction")
    report.update(frame=frame, fixture=FIXTURE, progress=progress, records=pieces,
                  local_coverage=coverage, final_checkpoint=terminal,
                  ct128_sha256=digest(reference / "ct128.gz"))
    output.mkdir()
    with (output / "grids.npz").open("xb") as stream:
        np.savez_compressed(stream, local=grid, shared=shared, ct=ct)
    report["grids_sha256"] = digest(output / "grids.npz")
    with (output / "clocks.json.gz").open("xb") as stream:
        payload = json.dumps(report, allow_nan=False, separators=(",", ":")).encode()
        stream.write(gzip.compress(payload, compresslevel=6, mtime=0))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frame", choices=("fixed", "rigid-rest"))
    for name in ("reference", "local", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    export(args.frame, args.reference, args.local, args.output)
