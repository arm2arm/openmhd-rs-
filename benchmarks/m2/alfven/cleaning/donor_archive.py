"""Audit every old and predicted W40 transport residual against its registered trajectory."""
import argparse
import gzip
import json
import math
from pathlib import Path

from advective_archive import ARCHIVE, LABELS, LIMIT, bound, review as rates
from replay import require, sha


DEFAULT = ARCHIVE.parent/"b01-donor-w40-20261215"
REVIEWER = "1aba4ee30fabbcc2c4e5ee3b9d1767b7b44955ea"
SLURM = {"standing-0": "3253", "travelling-0": "3254", "standing-1": "3255",
         "travelling-1": "3256", "standing-2": "3257", "travelling-2": "3258"}
CONTROLS = ("reverse", "unlimited", "generator")
ERRORS = ("transport", *CONTROLS)
GEOMETRY = ("incidences", "unresolved", "recovered")
COUNTS = (*GEOMETRY, "near_ties")


def summarize(stages, snapshots):
    return dict(stages=len(stages), cell_stages=512*len(stages),
                maxima={k: max(s[k] for s in stages) for k in ERRORS},
                sensitive_stages={k: sum(s[k] > LIMIT for s in stages) for k in CONTROLS},
                totals={k: sum(s[k] for s in stages) for k in COUNTS},
                snapshots=len(snapshots),
                recovered_faces=sum(s["recovered"] for s in snapshots),
                affected_snapshots=sum(s["recovered"] > 0 for s in snapshots))


def check_frame(report, label, reference, ticks):
    require(set(report) == {"label", "window", "schema", "job", "reference", "rows"}
            and report["label"] == label and type(report["window"]) is int and report["window"] == 40
            and report["schema"] == "m2c-b01-donor-v3" and report["job"] == SLURM[label]
            and report["reference"] == reference, "different donor stream")
    require(len(report["rows"]) == len(ticks) > 0, "missing donor step")
    stages, snapshots = [], []
    for row, tick in zip(report["rows"], ticks, strict=True):
        require(set(row) == {"first", "last", "old", "star"}
                and all(type(row[k]) is int and row[k] == tick[k] for k in ("first", "last")),
                "different donor clock")
        for stage in (row["old"], row["star"]):
            require(set(stage) == set(ERRORS+COUNTS), "missing transport control")
            for key in ERRORS:
                bound(stage[key], LIMIT if key == "transport" else math.inf)
            n = stage["incidences"]
            require(all(type(stage[k]) is int and stage[k] >= 0 for k in COUNTS)
                    and 512*5 <= n <= 512*256 and n % 2 == stage["unresolved"] % 2 == 0
                    and stage["near_ties"] <= n and stage["unresolved"] <= n
                    and 2*stage["recovered"] <= n, "invalid incidence counts")
            stages.append(stage)
        if snapshots:
            require(all(snapshots[-1][k] == row["old"][k] for k in GEOMETRY),
                    "mesh inventory changed at a shared endpoint")
        else:
            snapshots.append(row["old"])
        snapshots.append(row["star"])
    return stages, snapshots


def review(root):
    reference = (ARCHIVE/"verification.json").read_bytes()
    pins = rates(ARCHIVE)
    require(pins == json.loads(reference), "different advective archive")
    frames, files, stages, snapshots = {}, {}, [], []
    for label in LABELS:
        name = label+".json.gz"
        raw = (root/name).read_bytes()
        files[name] = sha(raw)
        ticks = json.loads(gzip.decompress((ARCHIVE/name).read_bytes()))["rows"]
        current, endpoints = check_frame(json.loads(gzip.decompress(raw)), label, pins["files"][name], ticks)
        frames[label] = summarize(current, endpoints)
        stages.extend(current)
        snapshots.extend(endpoints)
    require(len(stages) == pins["stages"] and len(snapshots) == pins["intervals"]+6, "donor census")
    return dict(schema="m2c-b01-donor-archive-v3", window=40, full_period=False, reviewer=REVIEWER,
                reference=sha(reference), jobs=SLURM, intervals=pins["intervals"], limit=LIMIT,
                frames=frames, files=files, **summarize(stages, snapshots))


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
    require(result == json.loads(path.read_bytes()), "different donor archive")
    print({k: v for k, v in result.items() if k not in ("frames", "files", "jobs", "reviewer", "reference")})
