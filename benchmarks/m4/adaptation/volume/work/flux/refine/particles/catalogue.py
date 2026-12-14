"""Verify the particle-sampling matrix and optionally recompute every measurement."""
import argparse
import csv
from io import StringIO
from itertools import product
import json
from math import isclose, isfinite
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from archive import DATA as CONTROL, compare, require, sha
from repeat import split

SOURCE = "71de638e0501b55238540faae04c80fa9410e867"
DATA = HERE.parents[7]/"tests/reference/m4_face_work"/SOURCE[:10]
FILES = ("PLAN.md", "COMPARISON.md", "repeat.py", "test_repeat.py", "sample.py", "execute.py", "test_sample.py", "../mesh.py",
         "../sampling.py", "../replay.py", "../first.py", "../test_forces.py",
         "../archive.py", "../../modes.py", "../../audit.py", "../../../force/live/verify.py")
GROUPS = tuple(f"{motion}-p{m}" for motion, m in product(("fixed", "drift"), (8, 16)))
CASES = tuple(f"{motion}-{rule}-g8p{m}{suffix}-sub2"
              for motion, rule, m, suffix in product(("fixed", "drift"),
                  ("spectral", "constant", "linear"), (8, 16), ("", "d16")))


def group(case):
    motion, _, grid, _ = case.split("-")
    return motion+"-"+grid[2:].removesuffix("d16")


def summary(records):
    buf = StringIO()
    csvfile = csv.writer(buf, lineterminator="\n")
    errors = ("gas", "particles", "potential", "sampled_rate", "analytic_rate")
    terms = ("gd", "force", "temporal", "motion", "flux", "gg", "dg",
             "dd_kick", "dd_deposited", "dd_diagonal", "dd", "total", "entropy")
    csvfile.writerow(("mesh_motion", "rule", "force_side", "particle_side", "level",
                      *errors, *terms, "min_entropy_change", "max_error"))
    for key in sorted(records):
        row = records[key]["report"]
        motion, rule, grid, _, level = key.split("-")
        values = [row["initial"][k] for k in errors]+[row["totals"][k] for k in terms]
        values += [min(x["entropy"] for x in row["intervals"]), max(row["errors"].values())]
        csvfile.writerow((motion, rule, grid[3:].removesuffix("d16"),
                          16 if grid.endswith("d16") else 8, level,
                          *(f"{v:.12g}" for v in values)))
    return buf.getvalue().encode("ascii")


def verify_record(key, record, meta, previous):
    case, level = key.rsplit("-", 1)
    n = int(level)
    row, receipt = record["report"], record["receipt"]
    require(n in (1, 2) and case in CASES, "registered case")
    require((case, n) == (row["case"], row["level"]) ==
            (receipt["case"], receipt["level"]), "case identity")
    require((n == 1 and previous is None) or
            (n == 2 and previous is not None and previous["case"] == case and
             previous["level"] == 1 and previous["entropy_decreases"] == 0), "predecessor")
    require(receipt["source"] == SOURCE == meta["source"] and
            receipt["binary"] == meta["binary"] and receipt["team"] == 4, "release")
    require(receipt["trace"] == row["trace"] and
            receipt["report"] == sha((json.dumps(row, sort_keys=True, allow_nan=False)+"\n").encode()),
            "measurement hash")
    control = None if "d16-sub2" in case else row["trace"]
    settings = dict(case=case, level=n, binary=meta["binary"], source=SOURCE,
                    control=control, previous=previous)
    raw = json.dumps(settings, indent=2, sort_keys=True, allow_nan=False)+"\n"
    require(receipt["control"] == control and receipt["settings"] == sha(raw.encode()),
            "settings or control")
    if control is None:
        require(set(record) == {"report", "receipt"}, "unexpected comparison")
    else:
        require(set(record) == {"report", "receipt", "comparison", "rejection"}, "control record")
        comp = record["comparison"]
        require(comp["repeat"] == comp["current"] == control and comp["current_native"] == row["digest"],
                "same-build control")
        require(comp["prior"] != control and comp["prior_native"] != row["digest"], "build identity")
        expected = dict(status="failed", trace=control, reference=comp["prior"]) if n == 1 else None
        require(record["rejection"] == expected, "rejected native comparison")
    require(len(row["intervals"]) == 2*n and len(row["divergence"]) == 3, "intervals")
    require(all(len(v) == 3 and all(0 <= z <= 1e-10 for z in v)
                for v in row["divergence"]), "magnetic diagnostics")
    require(all(0 <= z <= 1e-10 for z in row["errors"].values()), "replay tolerance")
    for term in ("particle energy split", "particle diagonal", "slab", "sampled rate",
                 "smooth rate", "particle potential error", "gas sine", "particle harmonics"):
        require(row["errors"][term] <= 1e-12, term)
    for interval in row["intervals"]:
        predicted = interval["dd_kick"]+interval["dd_deposited"]-interval["dd_diagonal"]
        require(abs(predicted-interval["dd"]) <= 1e-12, "particle pair work")
        total = sum(interval[t] for t in ("gg", "gd", "dg", "dd"))
        require(abs(total-interval["total"]) <= 1e-10, "combined work")
    require(row["entropy_decreases"] == sum(x["entropy"] < -1e-10 for x in row["intervals"]),
            "entropy stops")
    for term, value in row["totals"].items():
        require(isfinite(value) and isclose(value, sum(v[term] for v in row["intervals"]),
                                            abs_tol=1e-15, rel_tol=1e-13), term)
    return row


def verify_trace(record, raw, *, parent=False):
    row = record["report"]
    require(raw.count(b"\nRESUME\n") == 1 and
            raw.startswith(f"WAVE {row['case']} {row['level']} ".encode()), "trajectory identity")
    prefix, native = split(raw)
    if "d16-sub2" in row["case"]:
        require(not parent, "no earlier dense release")
    else:
        comp = record["comparison"]
        side = "prior" if parent else "current"
        require(sha(prefix) == comp["physical"], "physical trace changed")
        require(native == comp[side+"_native"] and sha(raw) == comp[side], "comparison digest")
    if not parent:
        require(sha(raw) == row["trace"] and native == row["digest"], "native restart")


def verify_traces(path, digest, records, replay, *, parent=False):
    if replay:
        from sample import SampleReplay
    require(sha(path.read_bytes()) == digest, "archive checksum")
    seen = set()
    with tarfile.open(path, "r|xz") as stream:
        for member in stream:
            require(member.isfile(), "regular members only")
            key, name = member.name.split("/")
            if parent and (name != "trace.txt" or "-g4p" in key):
                continue
            require(key in records and key not in seen and name == "trace.txt", "trace identity")
            seen.add(key)
            raw = stream.extractfile(member).read()
            row = records[key]["report"]
            verify_trace(records[key], raw, parent=parent)
            if replay and not parent:
                compare(row, SampleReplay(row["case"], row["level"]).measure(raw), key)
    require(seen == set(records), "trace coverage")


def verify(replay=False):
    meta = json.loads((DATA/"checks.json").read_bytes())
    require(meta["scripts"] == {p: sha((HERE/p).read_bytes()) for p in FILES}, "source digests")
    reports = (DATA/"reports.json").read_bytes()
    require(sha(reports) == meta["reports"], "reports checksum")
    records = json.loads(reports)
    seen, samples = set(), {8: set(), 16: set()}
    for case in CASES:
        previous = None
        for n in (1, 2):
            key = f"{case}-{n}"
            previous = verify_record(key, records[key], meta, previous)
            samples[16 if "d16-sub2" in case else 8].add(previous["initial"]["particle_hash"])
            seen.add(key)
            if previous["entropy_decreases"]:
                break
    require(set(records) == seen and len(records) == meta["cases"], "case coverage")
    require(len(samples[8]) == len(samples[16]) == 1 and
            samples[8].isdisjoint(samples[16]), "particle samples")
    require(summary(records) == (DATA/"measurements.csv").read_bytes(), "comparison table")
    controls = {k: v for k, v in records.items() if "d16-sub2" not in k}
    require(meta["controls"] == json.loads((CONTROL/"checks.json").read_bytes())["archive"],
            "prior release archive")
    require(set(meta["archives"]) == set(GROUPS), "archive groups")
    verify_traces(CONTROL/"waves.tar.xz", meta["controls"], controls, replay, parent=True)
    for name in GROUPS:
        subset = {k: v for k, v in records.items()
                  if group(v["report"]["case"]) == name}
        verify_traces(DATA/(name+".tar.xz"), meta["archives"][name], subset, replay)
    return records


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true", help="repeat all force and energy checks")
    records = verify(parser.parse_args().replay)
    print(len(records), "trajectories,", sum(len(v["report"]["intervals"]) for v in records.values()),
          "intervals,", sum(v["report"]["entropy_decreases"] for v in records.values()), "entropy decreases")
