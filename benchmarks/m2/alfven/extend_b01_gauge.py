"""Read the closed native B01 windows following the six quarter-period checkpoints."""
import argparse
from fractions import Fraction
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
from check_b01_gauge import LAST, PERIOD_WINDOWS, TICKS, words
from check_b01_extension import QUARTER, SERIES, parent_packet, verified_prefix
from advance_b01_slurm import closed_frame
from checkpoint_pair_data import file_pin
from evolution_inputs import RESOLVED_RESUME_PARENTS, ROUNDED_CHART
from review_b01_period import review_frame
from review_checkpoint_gauge import cross_rates, replay_window
from review_checkpoint_window import read_checkpoint
from review_initial import require
from slurm_b01_window import read


def locate(roots, wave, window):
    candidates = []
    for root in roots:
        case = root / wave / f"window{window}"
        if (case / "submissions.json").is_file():
            candidates.append((case, root))
    require(len(candidates) == 1, "unique original submission")
    case, root = candidates[0]
    receipt = root / f"{wave}-{window}-review.json"
    if not receipt.is_file():
        receipt = root / f"{wave}-review.json"
    data = read(receipt)
    submitted = read(case / "submissions.json")
    require(submitted["plan"] == file_pin(case / "prepared.json")
            and data["jobs"] == submitted["jobs"] and data["passed"] is True
            and data["full_period"] is False and len(data["pairs"]) == 2
            and all(p["wave"] == wave and p["window"] == window and p["passed"] is True
                    for p in data["pairs"]), "closed independent frame comparison")
    return case, receipt, data


def extract(roots, wave, boost, last, output, after=QUARTER):
    label = f"{wave}-{boost}"
    frames, record = verified_prefix(after)
    earlier = frames[label]
    require(type(last) is int and after < last <= PERIOD_WINDOWS, "bounded continuation")
    previous = earlier["windows"][-1]
    offset = tuple(previous["accepted_offset"])
    # Accumulate the accepted binary64 step lengths, including the prefix.
    elapsed = sum(Fraction(row["clock"]["duration"] * (b-a) / TICKS)
                  for row in earlier["windows"] for a, b, _, _ in row["intervals"])
    velocity, guide = earlier["reference_velocity"], earlier["guide"]
    exact, rate = cross_rates(velocity, guide)
    rows = []
    for window in range(after+1, last+1):
        case, receipt, review = locate(roots, wave, window)
        job = review["jobs"][label]
        stage, out, report, verified, parent = closed_frame(case, label, job)
        settings = report["case"]
        review_frame(report, verified["review"], wave, boost, window, parent,
                     RESOLVED_RESUME_PARENTS[settings["args"][0]])
        require(settings["periodic_chart"] == ROUNDED_CHART
                and all(settings[k] == v for k,v in earlier["rounded_family"].items())
                and parent["review_sha256"] == previous["review"]["sha256"]
                and parent["checkpoint_sha256"] == previous["checkpoint"]["sha256"]
                and file_pin(stage/"inputs/parent.bin") == previous["checkpoint"]
                and file_pin(stage/"inputs/parent-review.json") == previous["review"],
                "same solver and immediate parent")
        saved = read_checkpoint((stage/"inputs/parent.bin").read_bytes(), settings, include_gauge=True)
        end = read_checkpoint((out/"checkpoint.bin").read_bytes(), settings, include_gauge=True)
        clock = report["clock"]
        require(saved["time"] == previous["end"] == clock["start"] and clock["end"] == end["time"]
                and words(saved["gauge"]["offset"]) == words(offset)
                and all(words(c["gauge"]["velocity"]) == words(velocity)
                        and words(c["gauge"]["guide"]) == words(guide) for c in (saved, end)),
                "restart clock, gauge and mean field")
        entering = offset
        native = read(out/"result.json")
        with (out/"stdout.raw").open("rb") as stream:
            offset, duration, drift = replay_window(stream, native, clock, report["ledgers"], offset, rate)
        elapsed += duration
        require(words(offset) == words(end["gauge"]["offset"]) and drift <= 1e-9,
                "native replay of gauge and mean")
        previous = dict(window=window, job=job, end=end["time"], accepted_steps=report["intervals"],
                        review=verified["review"], checkpoint=verified["checkpoint"],
                        parent_checkpoint=saved["sha256"], parent_review=parent["review_sha256"],
                        native_sha256=report["raw_sha256"], native_bytes=native["native_stdout_bytes"],
                        comparison=file_pin(receipt), entering_offset=entering, accepted_offset=offset,
                        absolute_offset_roundoff=float(max(abs(Fraction(q)-elapsed*s)
                                                           for q,s in zip(offset, exact))),
                        max_stage_normalized_mean_drift=drift,
                        clock={k:clock[k] for k in ("start", "duration", "ticks")},
                        intervals=[[r["first"], r["last"], r["stages"]["predictor"]["mean"],
                                    r["stages"]["corrector"]["mean"]] for r in report["ledgers"]])
        rows.append(previous)
        if boost == 0:
            with (output / f"{wave}-{window}.json").open("xb") as target:
                target.write(receipt.read_bytes())
        print(label, window, job, report["intervals"], drift, flush=True)
    packet = dict(wave=wave, boost=boost, prefix=parent_packet(record, label, after),
                  solver=earlier["rounded_family"], windows=rows, full_period=False)
    raw = json.dumps(packet, separators=(",", ":"), sort_keys=True, allow_nan=False).encode()
    with (output / f"{label}.json.gz").open("xb") as target:
        target.write(gzip.compress(raw, compresslevel=6, mtime=0))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("wave", choices=LAST)
    cli.add_argument("boost", type=int, choices=range(3))
    cli.add_argument("last", type=int)
    cli.add_argument("output", type=Path)
    cli.add_argument("roots", type=Path, nargs="+")
    cli.add_argument("--after", type=int, default=QUARTER, choices=sorted(SERIES))
    args = cli.parse_args()
    extract(args.roots, args.wave, args.boost, args.last, args.output, args.after)
