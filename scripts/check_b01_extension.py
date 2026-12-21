"""Replay the B01 gauge and mean field past the quarter-period archive."""
import argparse
import gzip
import json
from pathlib import Path
import re

import check_b01_gauge as prefix
from check_b01_gauge import BOOSTS, LABELS, LAST, PACKET, PERIOD_WINDOWS, ROOT, digest, replay, require

DEFAULT = ROOT / "b01-gauge-w36-20261214"
THROUGH = 36
QUARTER = 32
SERIES = {QUARTER: PACKET, THROUGH: DEFAULT, 40: ROOT / "b01-gauge-w40-20261214",
          44: ROOT / "b01-gauge-w44-20261215", 48: ROOT / "b01-gauge-w48-20261215",
          52: ROOT / "b01-gauge-w52-20261215", 56: ROOT / "b01-gauge-w56-20261215",
          60: ROOT / "b01-gauge-w60-20261215", 64: ROOT / "b01-gauge-w64-20261215",
          68: ROOT / "b01-gauge-w68-20261215", 72: ROOT / "b01-gauge-w72-20261215",
          76: ROOT / "b01-gauge-w76-20261215", 80: ROOT / "b01-gauge-w80-20261215",
          84: ROOT / "b01-gauge-w84-20261216", 88: ROOT / "b01-gauge-w88-20261216",
          92: ROOT / "b01-gauge-w92-20261216", 96: ROOT / "b01-gauge-w96-20261220",
          100: ROOT / "b01-gauge-w100-20261220", 104: ROOT / "b01-gauge-w104-20261220",
          108: ROOT / "b01-gauge-w108-20261220"}


def packets(folder, through, after=QUARTER):
    frames, checks, pins = {}, {}, {}

    def read(name):
        raw = (folder/name).read_bytes()
        pins[name] = digest(raw)
        return json.loads(gzip.decompress(raw) if name.endswith(".gz") else raw)

    for label in LABELS:
        frames[label] = read(f"{label}.json.gz")
    for wave in LAST:
        for i in range(after+1, through+1):
            checks[wave, i] = read(f"{wave}-{i}.json")
    return frames, checks, pins


def comparison(wave, window, rows, receipt, solver):
    jobs = {f"{wave}-{i}": row["job"] for i, row in enumerate(rows)}
    require(receipt["jobs"] == jobs and receipt["passed"] is True and receipt["full_period"] is False
            and len(receipt["pairs"]) == 2, "three frames and both boost comparisons")
    for boost, pair in enumerate(receipt["pairs"], 1):
        group = [rows[0], rows[boost]]
        require(pair["passed"] is True and pair["schema"] == "m2c-b01-deforming-window-boost-v1"
                and pair["wave"] == wave and pair["window"] == window and pair["boost"] == list(BOOSTS[boost])
                and all(pair[key] == value for key, value in solver.items())
                and pair["native_workflows"] == ["slurm/"+r["job"] for r in group]
                and pair["intervals"] == [r["accepted_steps"] for r in group]
                and pair["parent_sha256"] == [r["parent_checkpoint"] for r in group]
                and pair["checkpoint_sha256"] == [r["checkpoint"]["sha256"] for r in group]
                and pair["raw_sha256"] == [r["native_sha256"] for r in group], "boost chain")
        require(len(pair["scaled_mean_difference"]) == 2
                and all(0 <= v <= 1e-9 for v in pair["scaled_mean_difference"])
                and [s["time"] for s in pair["snapshots"]] == [rows[0]["clock"]["start"], rows[0]["end"]]
                and all(s["owners"] == 512 and s["geometry_passed"] is True and s["state_passed"] is True
                        and 0 <= s["maximum_geometry"] <= 2e-11 and 0 <= s["maximum_normalized_L1"] <= 1e-8
                        for s in pair["snapshots"]), "boost limits")


def parent_packet(record, label, after):
    if after == QUARTER:
        return record["frames"][label]["packet"]
    return record["files"][label+".json.gz"]


def verify(earlier, record, frames, checks, pins, through, after=QUARTER):
    require(type(through) is int and type(after) is int and QUARTER <= after < through <= PERIOD_WINDOWS
            and set(earlier) == set(frames) == set(LABELS)
            and all(len(f["windows"]) == after for f in earlier.values())
            and set(checks) == {(w, i) for w in LAST for i in range(after+1, through+1)},
            "bounded coverage")
    jobs = {r["job"] for frame in earlier.values() for r in frame["windows"]}
    results, histories = {}, {}
    for label in LABELS:
        wave, number = label.split("-")
        base, data = earlier[label], frames[label]
        tail = data["windows"]
        require(data["wave"] == wave and data["boost"] == int(number)
                and data["prefix"] == parent_packet(record, label, after)
                and data["solver"] == base["rounded_family"] and data["full_period"] is False
                and len(tail) == through-after, "extension identity")
        prior = base["windows"][-1]
        comparisons = list(base["comparisons"])
        for i, row in enumerate(tail, after+1):
            require(row["window"] == i and row["parent_checkpoint"] == prior["checkpoint"]["sha256"]
                    and row["parent_review"] == prior["review"]["sha256"]
                    and row["comparison"] == pins[f"{wave}-{i}.json"], "disconnected checkpoint or review")
            require(re.fullmatch(r"[1-9][0-9]*", row["job"]) and row["job"] not in jobs
                    and row["native_bytes"] > 0 and re.fullmatch(r"[0-9a-f]{64}", row["native_sha256"])
                    and all(row[k]["bytes"] > 0 and re.fullmatch(r"[0-9a-f]{64}", row[k]["sha256"])
                            for k in ("checkpoint", "review")), "duplicate or invalid native record")
            jobs.add(row["job"])
            comparisons.append(dict(window=i, end=row["end"], comparison=row["comparison"]))
            prior = row
        # A window receipt or tail alone never covers a period. Only
        # the replay of the joined history can certify gauge coverage.
        joined = dict(base, windows=base["windows"]+tail, comparisons=comparisons,
                      full_period=through == PERIOD_WINDOWS)
        actual = replay(label, joined, through=through)
        histories[label] = joined
        results[label] = dict(stages=actual["stages"], end=actual["end"],
                              added_stages=2*sum(row["accepted_steps"] for row in tail),
                              native_bytes=sum(row["native_bytes"] for row in tail),
                              max_new_drift=max(r["max_stage_normalized_mean_drift"] for r in tail),
                              max_new_roundoff=max(r["absolute_offset_roundoff"] for r in tail))
    for (wave, i), receipt in checks.items():
        labels = [f"{wave}-{j}" for j in range(3)]
        rows = [frames[label]["windows"][i-after-1] for label in labels]
        comparison(wave, i, rows, receipt, earlier[labels[0]]["rounded_family"])
    require(len(jobs) == 6*through, "incomplete native inventory")
    return results, histories


def extend(folder, through, earlier, record, after):
    frames, checks, pins = packets(folder, through, after)
    results, joined = verify(earlier, record, frames, checks, pins, through, after)
    summary = dict(through=through, full_period=through == PERIOD_WINDOWS, files=pins, frames=results,
                   prefix=digest((SERIES[after]/"verification.json").read_bytes()),
                   maximum_new_L1=max(s["maximum_normalized_L1"] for c in checks.values()
                                      for pair in c["pairs"] for s in pair["snapshots"]))
    if after != QUARTER:
        summary["after"] = after
    return joined, summary


def verified_prefixes(through):
    """Yield every checked endpoint in order, replaying each from time zero.

    Later histories reuse the earlier records. Treat the results as read-only.
    A new traversal always rereads and verifies the archives on disk.
    """
    require(type(through) is int and through in SERIES, "unregistered prefix")
    earlier, record = prefix.load()
    prefix.check(earlier, record)
    after = QUARTER
    yield after, earlier, record
    for end, folder in sorted(SERIES.items()):
        if QUARTER < end <= through:
            earlier, record = extend(folder, end, earlier, record, after)
            require(record == json.loads((folder/"verification.json").read_bytes()),
                    "different extension evidence")
            after = end
            yield end, earlier, record


def verified_prefix(through):
    """Check the complete chain and return the requested history."""
    for end, frames, record in verified_prefixes(through):
        if end == through:
            return frames, record
    raise ValueError("incomplete prefix")


def analyze(folder, through, after=QUARTER):
    earlier, record = verified_prefix(after)
    return extend(folder, through, earlier, record, after)[1]


def checked(folder=DEFAULT):
    saved = json.loads((folder/"verification.json").read_bytes())
    actual = analyze(folder, THROUGH)
    require(saved == actual, "different extension evidence")
    return actual


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--collect", type=Path, help="directory with new packets and original comparisons")
    cli.add_argument("--through", type=int)
    cli.add_argument("--after", type=int, choices=sorted(SERIES), help="last archived window for collection")
    args = cli.parse_args()
    if args.collect:
        result = analyze(args.collect, THROUGH if args.through is None else args.through,
                         QUARTER if args.after is None else args.after)
        with (args.collect/"verification.json").open("x") as target:
            json.dump(result, target, indent=2, sort_keys=True, allow_nan=False)
            target.write("\n")
    else:
        end = max(SERIES) if args.through is None else args.through
        require(args.after is None and end > QUARTER, "use --collect to extend this archive")
        _, result = verified_prefix(end)
    print(sum(r["stages"] for r in result["frames"].values()), "stages through window",
          result["through"], "of", PERIOD_WINDOWS)
    if result["full_period"]:
        print("Full gauge and magnetic mean coverage. Wave accuracy requires separate review.")
    else:
        print("Full period remains open.")
