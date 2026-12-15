"""Recheck the six W40 advective-rate reports and their registered predecessors."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re

from archive import DEFAULT
from chain import LABELS
from origin_archive import DEFAULT_SCALAR, SIZE, review as origins
from replay import require, sha


ARCHIVE = DEFAULT.parent/"b01-advective-w40-20261215"
ORIGINS = DEFAULT.parent/"b01-origins-w40-20261215"
BINARY = "67e79c8b7c7364d4c0081a2d37360a30d159024ee3992d776aeb9368bb2c4d25"
SOURCE = "be97ec4678816ef4d8264563f4b84ce350d52beb572fb36b1a35889ad47f8975"
REVISION = "574a2d7805e4c27ea01bf6b3aaf247f452dfd903"
REVIEWER = "402ae42fd8a1fdf1d1e65b76ba3b059208147017"
SLURM = {"standing-1": "3164", "travelling-1": "3165", "standing-2": "3166",
         "travelling-2": "3167", "standing-0": "3168", "travelling-0": "3169"}
LIMIT = 2.e-13
BOUNDS = dict(velocity=LIMIT, jacobian=2.e-12, distortion=LIMIT, guide=LIMIT, raw=LIMIT)
CONTROLS = ("omit_gradient", "reverse_distortion", "transpose", "omit_reference")


def rebound(body, source=SOURCE, binary=BINARY):
    """Only for verifying the two identity fields in the saved digests."""
    data = body[:64] + bytes.fromhex(source) + body[96:104] + bytes.fromhex(binary) + body[136:-32]
    return sha(data + bytes.fromhex(sha(data)))


def bound(x, limit):
    require(type(x) is float and math.isfinite(x) and 0 <= x <= limit, "invalid or excessive residual")


def check_rows(rows, ticks):
    require(len(rows) == len(ticks) > 0, "missing rate pair")
    stages = []
    for row, tick in zip(rows, ticks, strict=True):
        require(set(row) == {"first", "last", "old", "star", "predictor", "corrector"}
                and type(row["first"]) is type(row["last"]) is int
                and [row["first"], row["last"]] == tick[:2], "different rate clock")
        for key in ("predictor", "corrector"):
            bound(row[key], LIMIT)
        for stage in (row["old"], row["star"]):
            require(set(stage) == set(BOUNDS) | set(CONTROLS), "missing gauge term or control")
            for key, x in stage.items():
                bound(x, BOUNDS.get(key, math.inf))
            stages.append(stage)
    peaks = {key: max(stage[key] for stage in stages) for key in stages[0]}
    peaks.update({key: max(row[key] for row in rows) for key in ("predictor", "corrector")})
    sensitive = {key: sum(stage[key] > LIMIT for stage in stages) for key in CONTROLS}
    return dict(intervals=len(rows), stages=len(stages), cells_per_stage=512,
                maxima=peaks, sensitive_stages=sensitive)


def check_frame(report, label, history, bodies):
    case = history["case"]
    require(report["schema"] == "m2c-b01-advective-rates-v1" and report["label"] == label
            and report["window"] == 40 and report["job"] == SLURM[label]
            and report["case"] == case and case["window"] == 40, "different wave, job or window")
    hashes = report["hashes"]
    require(set(hashes) == set(history["recorder"]) and hashes["binary"] == BINARY
            and hashes["fingerprint"] == SOURCE and hashes["parent"] == rebound(bodies[-2*SIZE:-SIZE])
            and hashes["checkpoint"] == rebound(bodies[-SIZE:]) and hashes["native"] != case["native"]
            and all(hashes["comparison_"+k] == case[k] for k in ("checkpoint", "native"))
            and hashes["predictors"] == history["recorder"]["predictors"]
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in (*hashes.values(), report["gauge"])),
            "wrong gauge checkpoint or predictor history")
    result = check_rows(report["rows"], history["rows"])
    require(result == report["summary"], "wrong rate summary")
    return result


def review(root):
    require(origins(ORIGINS) == json.loads((ORIGINS/"verification.json").read_bytes()),
            "changing grid archive")
    frames, files, gauges = {}, {}, set()
    for label in LABELS:
        history = json.loads(gzip.decompress((ORIGINS/(label+".json.gz")).read_bytes()))[-1]
        bodies = gzip.decompress((ORIGINS/(label+".bin.gz")).read_bytes())
        name = label+".json.gz"
        data = (root/name).read_bytes()
        files[name] = sha(data)
        report = json.loads(gzip.decompress(data))
        frames[label] = check_frame(report, label, history, bodies)
        gauges.add(report["gauge"])
    require(len(gauges) == 6, "duplicate gauge stream")
    counts = sum(r["intervals"] for r in frames.values())
    peaks = {k: max(r["maxima"][k] for r in frames.values()) for k in (*BOUNDS, "predictor", "corrector")}
    sensitive = {k: sum(r["sensitive_stages"][k] for r in frames.values()) for k in CONTROLS}
    return dict(schema="m2c-b01-advective-archive-v1", window=40, full_period=False,
                solver=REVISION, reviewer=REVIEWER, executable=BINARY, source=SOURCE,
                jobs=SLURM, intervals=counts, stages=2*counts, cell_stages=1024*counts,
                maxima=peaks, sensitive_stages=sensitive, frames=frames, files=files,
                origins=sha((ORIGINS/"verification.json").read_bytes()),
                scalar=sha((DEFAULT_SCALAR/"verification.json").read_bytes()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=ARCHIVE)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = review(args.root)
    path = args.root/"verification.json"
    if args.record:
        with path.open("x") as stream:
            json.dump(result, stream, indent=2, allow_nan=False, sort_keys=True)
            stream.write("\n")
    require(result == json.loads(path.read_bytes()), "different rate archive")
    print({k: result[k] for k in ("intervals", "cell_stages", "maxima", "sensitive_stages")})
