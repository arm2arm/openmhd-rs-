"""Join the direct magnetic solutions to the independently verified W40 clocks."""
import argparse
import gzip
import json
import math
from pathlib import Path

from advective_archive import LABELS, bound
from moving_archive import DEFAULT as MOVING, review as moving_review
from replay import require, sha
from screen_archive import DEFAULT as SCREEN
from screen_limits import ABSOLUTE, NORMAL


DEFAULT = MOVING.parent/"b01-direct-w40-20261215"
REVIEWER = "c99c47c04219c67c096dacb582de6c9e52a76c76"
SLURM = {"standing-1": "3821", "travelling-1": "3822", "standing-2": "3823",
         "travelling-2": "3824", "standing-0": "3825", "travelling-0": "3826"}
LIMITS = dict(potential=2.e-13, scalar=2.e-13, field=ABSOLUTE)
CONTROLS = ("omitted", "doubled")


def summarize(rows):
    stages = [row[k] for row in rows for k in ("old", "star")]
    maxima = {k: {name: max(row[k][name] for row in rows) for name in LIMITS}
              for k in ("predictor", "corrector")}
    return dict(intervals=len(rows), stages=len(stages), cell_stages=512*len(stages),
                faces=sum(s["faces"] for s in stages), max_normal=max(s["normal"] for s in stages),
                min_rhs=min(s["rhs"] for s in stages), opening_field=max(r["field"] for r in rows),
                maxima=maxima, controls={k: dict(minimum=min(r[k] for r in rows),
                                                 detected=sum(r[k] > LIMITS["potential"] for r in rows))
                                         for k in CONTROLS})


def check_frame(record, source, digest, label, *, schema="m2c-b01-direct-v1", jobs=SLURM, extra=()):
    require(set(record) == {"label", "schema", "window", "source", "job", "recorder", "hashes", "rows"}
            and record["schema"] == schema and record["label"] == label == source["label"]
            and record["job"] == jobs[label] and record["source"] == digest
            and record["window"] == source["window"] == 40
            and all(record[k] == source[k] for k in ("hashes", "recorder")), "source identity")
    rows = record["rows"]
    require(len(rows) == len(source["rows"]) > 0, "missing interval")
    for row, tick in zip(rows, source["rows"], strict=True):
        require(set(row) == {"first", "last", "old", "star", "field", "predictor", "corrector", *CONTROLS, *extra}
                and all(type(row[k]) is int and row[k] == tick[k] for k in ("first", "last")), "clock")
        for key in ("old", "star"):
            stage = row[key]
            require(set(stage) == {"normal", "rhs", "faces"} and type(stage["faces"]) is int
                    and stage["faces"] == tick[key]["faces"] > 0, "face inventory")
            bound(stage["normal"], NORMAL)
            bound(stage["rhs"], math.inf)
        bound(row["field"], ABSOLUTE)
        for k in ("predictor", "corrector"):
            require(row[k].keys() == LIMITS.keys(), "missing magnetic component")
            for name in LIMITS:
                bound(row[k][name], LIMITS[name])
        for k in CONTROLS:
            bound(row[k], math.inf)
    return rows


def review(root):
    moving = moving_review(MOVING)
    require(moving == json.loads((MOVING/"verification.json").read_bytes()), "changed moving census")
    frames, files, rows = {}, {}, []
    for label in LABELS:
        name = label + ".json.gz"
        raw = (root/name).read_bytes()
        files[name] = sha(raw)
        source = json.loads(gzip.decompress((MOVING/name).read_bytes()))
        current = check_frame(json.loads(gzip.decompress(raw)), source, sha((SCREEN/name).read_bytes()), label)
        frames[label] = summarize(current)
        rows.extend(current)
    report = summarize(rows)
    require(all(report[k] == moving[k] for k in ("intervals", "stages", "cell_stages", "faces")),
            "different W40 population")
    return dict(schema="m2c-b01-direct-archive-v1", window=40, full_period=False, reviewer=REVIEWER,
                moving=sha((MOVING/"verification.json").read_bytes()), limits=LIMITS, normal_limit=NORMAL,
                jobs=SLURM, frames=frames, files=files, **report)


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
    require(result == json.loads(path.read_bytes()), "different direct solve archive")
    print({k: result[k] for k in ("intervals", "stages", "cell_stages", "faces", "max_normal",
                                  "min_rhs", "opening_field", "maxima", "controls")})
