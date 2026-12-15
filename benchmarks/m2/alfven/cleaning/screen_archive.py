"""Verify the compact W40 screened induction histories with the standard library."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re

from advective_archive import ARCHIVE, LABELS, ORIGINS, SIZE, bound, rebound, review as rates
from replay import require, sha
from screen_limits import ABSOLUTE, BINARY, FLOOR, JOBS, NORMAL, SOURCE


DEFAULT = ARCHIVE.parent/"b01-screen-w40-20261215"
RECORDER = "bbbf38b7c9e76b7fa45d6d82da62c6b0f7ba3264"
REVIEWER = "d4c78d2c01cf392d4b265d261bdbe627b531c117"
SLURM = {"standing-1": "3293", "travelling-1": "3294", "standing-2": "3295",
         "travelling-2": "3296", "standing-0": "3297", "travelling-0": "3298"}
CONTROLS = ("unscreened", "swapped", "static")
BOUNDS = dict(field=ABSOLUTE, defect=ABSOLUTE, normal=NORMAL)


def summarize(stages):
    return dict(stages=len(stages), cell_stages=512*len(stages),
                maxima={k: max(s[k] for s in stages) for k in (*BOUNDS, *CONTROLS, "rhs")},
                minimum_rhs=min(s["rhs"] for s in stages),
                below_floor=sum(s["rhs"] <= FLOOR for s in stages),
                sensitive_stages={k: sum(s[k] > NORMAL for s in stages) for k in CONTROLS})


def check_rows(rows, ticks):
    require(len(rows) == len(ticks) > 0, "missing screen step")
    stages = []
    for row, tick in zip(rows, ticks, strict=True):
        require(set(row) == {"first", "last", "old", "star"}
                and all(type(row[k]) is int and row[k] == tick[k] for k in ("first", "last")),
                "different screen clock")
        for stage, factor in ((row["old"], .5), (row["star"], 1.)):
            require(set(stage) == set(BOUNDS) | set(CONTROLS) | {"rhs"}, "missing screen quantity")
            for key, x in stage.items():
                bound(x, BOUNDS.get(key, math.inf))
            if stage["rhs"] <= FLOOR:
                require(stage["normal"] <= FLOOR and stage["unscreened"] <= FLOOR,
                        "inconsistent zero RHS")
            else:
                # The reverse triangle inequality ties this control to the
                # residual for exactly the same z, d, C and stage time.
                require(abs(stage["swapped"]-factor) <= stage["normal"]+1.e-14,
                        "inconsistent stage-time control")
            stages.append(stage)
    return stages


def check_frame(record, label, reference, original, checkpoints):
    require(set(record) == {"label", "window", "schema", "job", "recorder", "hashes",
                            "screen", "reference", "gauge", "rows"} and record["label"] == label
            and type(record["window"]) is int and record["window"] == 40
            and record["schema"] == "m2c-b01-screen-v1" and record["job"] == SLURM[label]
            and record["recorder"] == JOBS[label] and record["reference"] == reference
            and record["gauge"] == original["gauge"], "different screen stream")
    hashes = record["hashes"]
    require(set(hashes) == set(original["hashes"])
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in (*hashes.values(), record["screen"]))
            and hashes["binary"] == BINARY and hashes["fingerprint"] == SOURCE
            and hashes["parent"] == rebound(checkpoints[-2*SIZE:-SIZE], SOURCE, BINARY)
            and hashes["checkpoint"] == rebound(checkpoints[-SIZE:], SOURCE, BINARY)
            and all(hashes[k] == original["hashes"][k]
                    for k in ("comparison_native", "comparison_checkpoint", "predictors")),
            "different checkpoint or trajectory")
    return check_rows(record["rows"], original["rows"])


def review(root):
    reference = (ARCHIVE/"verification.json").read_bytes()
    pins = rates(ARCHIVE)
    require(pins == json.loads(reference), "different advective archive")
    frames, files, screens, stages = {}, {}, set(), []
    for label in LABELS:
        name = label+".json.gz"
        raw = (root/name).read_bytes()
        files[name] = sha(raw)
        record = json.loads(gzip.decompress(raw))
        original = json.loads(gzip.decompress((ARCHIVE/name).read_bytes()))
        bodies = gzip.decompress((ORIGINS/(label+".bin.gz")).read_bytes())
        current = check_frame(record, label, pins["files"][name], original, bodies)
        screens.add(record["screen"])
        frames[label] = summarize(current)
        stages.extend(current)
    require(len(screens) == 6 and len(stages) == pins["stages"], "screen census")
    return dict(schema="m2c-b01-screen-archive-v1", window=40, full_period=False, reviewer=REVIEWER,
                reference=sha(reference), jobs=SLURM, intervals=pins["intervals"], limits=BOUNDS,
                recorder=RECORDER, recorder_jobs=JOBS, executable=BINARY, source=SOURCE,
                frames=frames, files=files, **summarize(stages))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=DEFAULT)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = review(args.root)
    path = args.root/"verification.json"
    if args.record:
        with path.open("x") as stream:
            json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
    require(result == json.loads(path.read_bytes()), "different screen archive")
    print({k: result[k] for k in ("intervals", "stages", "cell_stages", "maxima", "minimum_rhs",
                                  "below_floor", "sensitive_stages")})
