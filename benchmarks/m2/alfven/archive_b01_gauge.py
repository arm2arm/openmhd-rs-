"""Extract only the clocks, checkpoint offsets and measured means for public replay."""
import argparse
import gzip
import json
from pathlib import Path

from checkpoint_pair_data import file_pin
from replay_completed_gauge import BASE, LAST, PREFIX, PREVIOUS
from review_checkpoint_window import read_checkpoint
from review_initial import require
from slurm_b01_window import read


def pack(root, audit, wave, boost, quarter=None):
    label = f"{wave}-{boost}"
    plan = read(root / PREVIOUS / label / "plan.json")
    saved = audit / (label + ".json")
    result = read(saved)
    require(result["passed"] is True and result["full_period"] is False
            and result["reviewed_prefix"]["windows"] == len(plan["windows"]) == PREFIX
            and result["reviewed_prefix"]["report"] == file_pin(root / PREVIOUS / label / "review.json")
            and result["wave"] == wave and result["boost"] == boost
            and len(result["windows"]) == LAST[wave], "closed gauge chain")
    if quarter:
        comparison, recovered = quarter
        extra = read(comparison / (label + ".json"))
        require(wave == "standing" and extra["standing"] == label and extra["passed"] is True
                and extra["prefix"] == file_pin(saved) and extra["window"]["window"] == 32,
                "same standing prefix and recovered comparison")
        result["windows"].append(extra["window"])
        result["comparisons"].append(dict(window=32, end=extra["window"]["end"],
                                         comparison=file_pin(comparison / "standing-0.json")))
    for index, row in enumerate(result["windows"], 1):
        if index <= PREFIX:
            entry = plan["windows"][index-1]
            require(entry["job"] == row["job"], "prefix job")
            stage = (Path(entry["case_directory"]) if "case_directory" in entry
                     else Path(entry["path"]) / "cases" / label)
        elif wave == "standing" and index == 32 and boost == 2:
            stage = recovered
        else:
            stage = root / BASE / wave / f"window{index}" / "cases" / label
        output = stage / "runs" / row["job"]
        require(file_pin(output / "review.json") == row["review"]
                and file_pin(output / "checkpoint.bin") == row["checkpoint"], "native review and endpoint")
        record = read(output / "review.json")
        case = record["case"]
        clock = record["clock"]
        final = read_checkpoint((output / "checkpoint.bin").read_bytes(), case, include_gauge=True)
        require((case["wave"],case["boost"],case["window"]) == (wave,boost,index)
                and record["raw_sha256"] == row["native_sha256"] and record["passed"] is True
                and clock["end"] == row["end"] == final["time"]
                and list(final["gauge"]["offset"]) == row["accepted_offset"]
                and list(final["gauge"]["velocity"]) == result["reference_velocity"]
                and list(final["gauge"]["guide"]) == result["guide"], "physical endpoint and gauge")
        row["clock"] = {key:clock[key] for key in ("start","ticks","duration")}
        row["intervals"] = [[r["first"],r["last"],r["stages"]["predictor"]["mean"],
                             r["stages"]["corrector"]["mean"]] for r in record["ledgers"]]
    return result


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("audit", type=Path)
    cli.add_argument("wave", choices=LAST)
    cli.add_argument("boost", type=int, choices=range(3))
    cli.add_argument("output", type=Path)
    cli.add_argument("--quarter", nargs=2, type=Path, metavar=("COMPARISON","RECOVERED_CASE"))
    args = cli.parse_args()
    packet = pack(args.root, args.audit, args.wave, args.boost, args.quarter)
    raw = json.dumps(packet, sort_keys=True, separators=(",",":"), allow_nan=False).encode()
    with args.output.open("xb") as target:
        target.write(gzip.compress(raw, compresslevel=6, mtime=0))
