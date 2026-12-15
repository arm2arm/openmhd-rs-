"""Audit physical W40 induction and electromotive ledgers with their signed inputs."""
import argparse
import gzip
import json
import math
from pathlib import Path

from advective_archive import LABELS, bound
from donor_archive import DEFAULT as DONOR, review as donor_review
from replay import require, sha
from screen_archive import DEFAULT as SCREEN, review as screen_review


DEFAULT = SCREEN.parent/"b01-flux-w40-20261215"
REVIEWER = "842b89976535f2719bdce19e7dc2d849900ca472"
SLURM = {"standing-1": "3308", "travelling-1": "3309", "standing-2": "3310",
         "travelling-2": "3311", "standing-0": "3312", "travelling-0": "3313"}
BOUNDS = dict(emf=2.e-12, target=2.e-11, conservation=2.e-12)
CONTROLS = dict(omit_normal=BOUNDS["emf"], omit_auxiliary=BOUNDS["emf"],
                pure_hll=BOUNDS["emf"], fixed_volume=BOUNDS["target"])


def summarize(stages):
    return dict(stages=len(stages), cell_stages=512*len(stages),
                maxima={k: max(s[k] for s in stages) for k in (*BOUNDS, *CONTROLS)},
                faces=sum(s["faces"] for s in stages),
                unresolved=sum(s["unresolved"] for s in stages),
                sensitive_stages={k: sum(s[k] > limit for s in stages) for k, limit in CONTROLS.items()})


def check_frame(record, screen, donor, label):
    require(set(record) == set(screen) and record["label"] == label
            and record["schema"] == "m2c-b01-flux-v1" and record["job"] == SLURM[label]
            and all(record[k] == screen[k] for k in screen if k not in ("schema", "job", "rows"))
            and record["reference"] == donor["reference"], "changed source stream")
    require(len(record["rows"]) == len(screen["rows"]) == len(donor["rows"]) > 0, "missing step")
    stages = []
    for row, tick, inventory in zip(record["rows"], screen["rows"], donor["rows"], strict=True):
        require(set(row) == {"first", "last", "old", "star"}
                and all(type(row[k]) is int and row[k] == tick[k] == inventory[k] for k in ("first", "last")),
                "different flux clock")
        for key in ("old", "star"):
            stage = row[key]
            require(set(stage) == set(BOUNDS) | set(CONTROLS) | {"faces", "unresolved"}
                    and type(stage["faces"]) is type(stage["unresolved"]) is int
                    and 2*stage["faces"] == inventory[key]["incidences"]
                    and 2*stage["unresolved"] == inventory[key]["unresolved"], "face inventory")
            for name in (*BOUNDS, *CONTROLS):
                bound(stage[name], BOUNDS.get(name, math.inf))
            stages.append(stage)
    return stages


def review(root):
    donor = donor_review(DONOR)
    screen = screen_review(SCREEN)
    require(donor == json.loads((DONOR/"verification.json").read_bytes())
            and screen == json.loads((SCREEN/"verification.json").read_bytes())
            and donor["reference"] == screen["reference"], "changed inputs")
    frames, files, stages = {}, {}, []
    for label in LABELS:
        name = label+".json.gz"
        raw = (root/name).read_bytes()
        files[name] = sha(raw)
        sources = json.loads(gzip.decompress((SCREEN/name).read_bytes()))
        inventory = json.loads(gzip.decompress((DONOR/name).read_bytes()))
        current = check_frame(json.loads(gzip.decompress(raw)), sources, inventory, label)
        frames[label] = summarize(current)
        stages.extend(current)
    require(len(stages) == screen["stages"], "flux stage census")
    return dict(schema="m2c-b01-flux-archive-v1", window=40, full_period=False, reviewer=REVIEWER,
                donor=sha((DONOR/"verification.json").read_bytes()),
                screen=sha((SCREEN/"verification.json").read_bytes()), intervals=screen["intervals"],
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
    require(result == json.loads(path.read_bytes()), "different flux archive")
    print({k: result[k] for k in ("intervals", "stages", "cell_stages", "faces", "unresolved",
                                  "maxima", "sensitive_stages")})
