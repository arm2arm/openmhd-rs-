"""Export inert observations from the two reviewed B01 standing-wave frames."""

import hashlib
import json
import mmap
from pathlib import Path
import struct
import sys

from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import require, split_checkpoint_translation
from review_checkpoint_window import checkpoint_snapshot, read_checkpoint
from review_evolution import RawLines, snapshot_header
from review_metric_event_window import snapshot_bytes


def word(number):
    return struct.pack(">d", number).hex()


def observed_model(body):
    # The reviewed split envelope starts with the uniform velocity word tuple.
    # Skip its two source identities and the wave-specific metadata record.
    offset = 32 + 24
    for _ in range(3):
        size = struct.unpack_from("<Q", body, offset)[0]
        offset += 8 + size
    model = struct.unpack_from("<8d", body, offset + 48)
    time, *origin = struct.unpack_from("<4d", body, offset + 112)
    return model, time, origin


def export(stage, dest, pair, job):
    case_dir, output, review, verified, _ = closed_frame(stage, f"standing-{pair}", job)
    with (output/"stdout.raw").open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        require(hashlib.sha256(raw).hexdigest() == review["raw_sha256"], "original full raw trace")
        for location, member, index, report_key in (
            ("initial", case_dir/"inputs/parent.bin", 0, "initial_snapshot_sha256"),
            ("final", output/"checkpoint.bin", review["intervals"], "snapshot_sha256"),
        ):
            body = member.read_bytes()
            step = read_checkpoint(body, review["case"])
            pinned = review["parent_sha256"] if not index else verified["checkpoint"]["sha256"]
            require(step["sha256"] == pinned, "exact reviewed starting or final checkpoint")
            model, time, origin = observed_model(body)
            require(time == step["time"], "time of the exported accepted observation")
            position = raw.find(f"\nSNAPSHOT {index} ".encode("ascii"))
            require(position >= 0, "actual archived observation")
            raw.seek(position + 1)
            snapshot = snapshot_bytes(RawLines(raw), index, len(step["owners"]), time)
            require(checkpoint_snapshot(snapshot, step) == review[report_key], "same archived owner and polygon words")
            rows = {r[1].decode("ascii"): r for line in snapshot.splitlines() if (r := line.split())[0] == b"CELL"}
            require(rows.keys() == step["owners"].keys(), "complete observation owners")
            name = dest / f"{job}-{location}"
            name.mkdir()
            with (name/"catalog.txt").open("x") as catalog, (name/"observation.txt").open("x") as values:
                catalog.write("domain periodic 0 0 0 1 1 1\n")
                boost = split_checkpoint_translation(review["case"])
                values.write("m2c-b01-induction-observation-v1 "
                             + " ".join(map(word, (time, *model, *boost, *origin))) + "\n")
                for owner, (point, winding, velocity, state) in step["owners"].items():
                    catalog.write(f"cell {owner} " + " ".join(map(str, (*point, *winding, *velocity, 0))) + "\n")
                    cell = rows[owner]
                    volume_and_field = [cell[11], *cell[21:24]]
                    values.write(f"CELL {owner} " + " ".join(map(word, state)) + " "
                                 + " ".join(part.decode("ascii") for part in volume_and_field) + "\n")
            receipt = dict(workflow=verified["workflow"], location=location,
                           checkpoint=dict(sha256=step["sha256"], bytes=step["bytes"]), review=verified["review"],
                           raw_sha256=review["raw_sha256"], snapshot_sha256=review[report_key],
                           catalog=file_pin(name/"catalog.txt"), observation=file_pin(name/"observation.txt"))
            with (name/"observation.json").open("x") as f:
                json.dump(receipt, f, indent=2, sort_keys=True)
                f.write("\n")


if __name__ == "__main__":
    root, dest = map(Path, sys.argv[1:])
    dest.mkdir()
    for frame, job in ((0, "550"), (1, "551")):
        export(root, dest, frame, job)
