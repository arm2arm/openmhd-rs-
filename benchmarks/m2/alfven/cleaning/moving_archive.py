"""Verify the W40 surface-transport replay against the archived physical face census."""
import argparse
import gzip
import json
import math
from pathlib import Path

from advective_archive import LABELS, bound
from flux_archive import DEFAULT as FLUX, review as flux_review
from replay import require, sha


DEFAULT = FLUX.parent/"b01-moving-w40-20261215"
REVIEWER = "fbb4d19767988d587d6e993652f925b5755bbeb7"
SLURM = {"standing-1": "3342", "travelling-1": "3343", "standing-2": "3344",
         "travelling-2": "3345", "standing-0": "3346", "travelling-0": "3347"}
BOUNDS = dict(field=2.e-12, rate=2.e-12, closure=2.e-12, mean=2.e-12, miss=2.e-13)
CONTROLS = ("fixed_fit", "fixed_surface", "fixed_volume")
COUNTS = ("faces", "edges", "zero_edges", "multiple")


def summarize(stages):
    return dict(stages=len(stages), cell_stages=512*len(stages),
                maxima={k: max(s[k] for s in stages) for k in (*BOUNDS, *CONTROLS)},
                sensitive_stages={k: sum(s[k] > BOUNDS["rate"] for s in stages) for k in CONTROLS},
                **{k: sum(s[k] for s in stages) for k in COUNTS})


def check_frame(record, flux, label):
    require(set(record) == set(flux) and record["label"] == label
            and record["schema"] == "m2c-b01-moving-v1" and record["job"] == SLURM[label]
            and all(record[k] == flux[k] for k in flux if k not in ("schema", "job", "rows")),
            "changed source stream")
    require(len(record["rows"]) == len(flux["rows"]) > 0, "missing step")
    stages = []
    for row, tick in zip(record["rows"], flux["rows"], strict=True):
        require(set(row) == {"first", "last", "old", "star"}
                and all(type(row[k]) is int and row[k] == tick[k] for k in ("first", "last")),
                "different moving clock")
        for key in ("old", "star"):
            stage = row[key]
            require(set(stage) == set(BOUNDS) | set(CONTROLS) | set(COUNTS)
                    and all(type(stage[k]) is int for k in COUNTS)
                    and stage["faces"] == tick[key]["faces"] > 0
                    and stage["edges"] >= 3*stage["faces"]
                    and all(0 <= stage[k] <= stage["edges"] for k in ("zero_edges", "multiple")),
                    "face and edge census")
            for name in (*BOUNDS, *CONTROLS):
                bound(stage[name], BOUNDS.get(name, math.inf))
            if key == "old" and stages:
                require(all(stage[k] == stages[-1][k] for k in (*COUNTS, "miss", "closure")),
                        "changed shared geometry")
            stages.append(stage)
    return stages


def review(root):
    flux = flux_review(FLUX)
    require(flux == json.loads((FLUX/"verification.json").read_bytes()), "changed flux input")
    frames, files, stages = {}, {}, []
    for label in LABELS:
        name = label+".json.gz"
        raw = (root/name).read_bytes()
        files[name] = sha(raw)
        source = json.loads(gzip.decompress((FLUX/name).read_bytes()))
        current = check_frame(json.loads(gzip.decompress(raw)), source, label)
        frames[label] = summarize(current)
        stages.extend(current)
    require(len(stages) == flux["stages"], "moving stage census")
    return dict(schema="m2c-b01-moving-archive-v1", window=40, full_period=False, reviewer=REVIEWER,
                flux=sha((FLUX/"verification.json").read_bytes()), intervals=flux["intervals"],
                limits=BOUNDS, jobs=SLURM, frames=frames, files=files, **summarize(stages))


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
    require(result == json.loads(path.read_bytes()), "different moving archive")
    print({k: result[k] for k in ("intervals", "stages", "cell_stages", *COUNTS,
                                  "maxima", "sensitive_stages")})
