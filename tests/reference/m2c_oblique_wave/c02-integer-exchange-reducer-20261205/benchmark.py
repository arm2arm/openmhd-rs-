"""Time exact accumulation on sealed standing-wave face bins."""

import hashlib
import importlib.util
import json
from pathlib import Path
import statistics
import sys
import time

from checkpoint_pair_data import file_pin, records
from compare_coupled_branches import ExchangeDifference
from review_initial import require


def original(path):
    spec = importlib.util.spec_from_file_location("original_exchange", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module.ExchangeDifference


def source(root, job):
    output = root / "output"
    verified = json.loads((output / "verified.json").read_bytes())
    native, review = (
        json.loads((output / name).read_bytes()) for name in ("result.json", "review.json")
    )
    require(verified["workflow"] == native["workflow"] == review["workflow"] == f"slurm/{job}"
            and verified["passed"] is True and review["passed"] is True
            and file_pin(output / "review.json") == verified["review"]
            and file_pin(output / "result.json") == verified["native"]
            and review["pair_records"] == verified["pair_records"], "original reviewed archive")
    return records(output / "pair-records.gz", native, review), file_pin(output / "review.json")


def run(kind, header, pairs):
    start, cpu = time.monotonic(), time.process_time()
    exchange = kind(header["scales"], header["duration"] / header["ticks"])
    for coarse, fine in pairs:
        exchange.add_bin(coarse, fine)
    result = exchange.finish()
    body = (json.dumps(result, default=str, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    return body, dict(wall=time.monotonic() - start, cpu=time.process_time() - cpu,
                      counts=result["counts"], sha256=hashlib.sha256(body).hexdigest())


def main():
    root = Path(sys.argv[1])
    lower, lower_review = source(root / "c02-standing-fourth-level8-newton-lnnew26-a02", 492)
    upper, upper_review = source(root / "c02-standing-fourth-level9-newton-lnnew26", 545)
    coarse, fine = next(lower), next(upper)
    require((coarse["level"], fine["level"]) == (8, 9)
            and all(coarse[name] == fine[name] for name in ("initial", "ticks", "duration", "plan_sha256", "scales")),
            "same reviewed standing window")
    selected = []
    interval = next(lower)
    for _ in range(12):
        finest = next(upper)
        if finest.left == interval.right:
            interval = next(lower)
        require(interval.left <= finest.left < finest.right <= interval.right, "paired interval")
        selected.append((interval, finest))
    lower.close()
    upper.close()
    before = original(Path("baseline.py"))
    passes = []
    for index, (arm, kind) in enumerate((
        ("baseline", before), ("candidate", ExchangeDifference),
        ("candidate", ExchangeDifference), ("baseline", before),
    )):
        body, receipt = run(kind, fine, selected)
        if index == 0:
            expected = body
        require(body == expected, "identical directed physical and clock bounds")
        with Path(f"{index}-{arm}-report.json").open("xb") as stream:
            stream.write(body)
        passes.append(dict(arm=arm, **receipt))
    medians = {
        arm: dict(wall=statistics.median(r["wall"] for r in passes if r["arm"] == arm),
                  cpu=statistics.median(r["cpu"] for r in passes if r["arm"] == arm))
        for arm in ("baseline", "candidate")
    }
    widths_match = sum(
        branch.h == fine["duration"] * (branch.right - branch.left) / fine["ticks"]
        for pair in selected for branch in pair
    )
    print(json.dumps(dict(jobs=[492, 545], reviews=[lower_review, upper_review], measurements=passes,
                          medians=medians, fine_intervals=len(selected), matched_width_terms=widths_match,
                          first_tick=selected[0][1].left, last_tick=selected[-1][1].right,
                          complete_pair=False, identical_reports=True), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
