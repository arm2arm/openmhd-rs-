"""Audit the motion comparison, with optional NumPy replay of all 72 intervals."""
import argparse
import csv
import json
import lzma
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import check_cadence as earlier
from check_cadence import checked, compare, require, sha, summary

SOURCE = "b9922fcf18fca846c30695a22bd057193377540d"
BINARY = "ca9c92ed792f18726ae38dfcd68f9dd945aa3466ac082f6aaaa1c891fb9e35ff"
REVIEW = "bbda0d2159b3533c6f565d1ba46b81e185366827"
DATA = earlier.DATA.parent / SOURCE[:10]
MANIFEST = "9c48a5cf136f3932fa4b9c8f919653c4357deee1fe219c7ca13120e5275ecf3e"
GROUPS = tuple(f"{motion}-spectral-g8p16{sample}" for motion in ("drift", "advect", "fluid")
               for sample in ("", "d16"))
CLOCKS = {"B": ("sub1", 4, 4), "D": ("hold2", 8, 4), "C": ("sub2", 8, 8)}


def earlier_runs(group, reports, controls, archives):
    """Reuse the two archived histories after verifying their build-specific digests."""
    if group.startswith("advect-"):
        return {}
    records = {label: reports[group + "-" + label] for label in "ABC"}
    return {label: data for label, data in earlier.histories(group, records, controls, archives)
            if label in ("B", "C")}


def check_case(group, label, info, row, prior, jobs):
    key = group + "-" + label
    suffix, cycles, paths = CLOCKS[label]
    method = group + "-" + suffix
    require((row["case"], row["level"], row["schedule"], row["cycles"], row["paths"]) ==
            (method, 2, label, cycles, paths), "schedule")
    if label in prior:
        body, marker, digest = prior[label].rpartition(b"\nMATCH ")
        require(marker and re.fullmatch(rb"[0-9a-f]{64}\n", digest), "previous digest")
        raw = body + marker + row["digest"].encode() + b"\n"
    else:
        raw = lzma.decompress(checked(DATA / (key + ".txt.xz"), info["packed_sha256"]))
    require(sha(raw) == row["trace"] and len(info["runs"]) == 2, "recorded outputs")
    for run in info["runs"]:
        require(run["job"] not in jobs and 0 < run["seconds"] < 1200
                and run["sha256"] == row["trace"], "repeat")
        jobs.add(run["job"])
    require(raw.startswith(f"WAVE {method} 2 ".encode()) and re.fullmatch("[0-9a-f]{64}", row["digest"])
            and raw.endswith(("MATCH "+row["digest"]+"\n").encode()), "native restart")
    body, resumed = raw.split(b"\nRESUME\n")
    start = body.index(b"SAMPLE 2 0 ")
    end = body.index(b"ENDPOINT 4 ")
    require(body[start:end] == resumed.rsplit(b"MATCH ", 1)[0], "restart history")
    initial = body.split(b"\n", 1)[1].split(b"\nSAMPLE 0 1 ", 1)[0]
    require(sha(initial) == row["opening"], "initial state")
    require(len(row["motion"]) == (0 if group.startswith("drift-") else 4)
            and len(row["intervals"]) == 4 and len(row["divergence"]) == 3, "interval coverage")
    values = summary(row)
    require(row["entropy_decreases"] == 0 and values["min_entropy_change"] >= -1e-10
            and values["max_error"] <= 1e-10 and values["max_divergence"] <= 1e-10
            and values["max_slab_error"] <= 1e-12, "physical checks")
    return raw


def verify(replay):
    if replay:
        from paths import measure, compare_group
    meta = json.loads(checked(DATA / "checks.json", MANIFEST))
    require((meta["source"], meta["review"], meta["binary"]) == (SOURCE, REVIEW, BINARY), "build")
    require((meta["workers"], meta["blas_threads"]) == (4, 1), "team")
    for name in ("PLAN.md", "paths.py", "test_paths.py", "run.py"):
        checked(HERE / name, meta["inputs"][name])
    rows = json.loads(lzma.decompress(checked(DATA / "reports.json.xz", meta["reports"])))
    require(set(rows) == set(meta["cases"]) == {g + "-" + k for g in GROUPS for k in CLOCKS}, "cases")
    old = json.loads(checked(earlier.DATA / "checks.json",
                             "9c44ef5d54b473c454704492b1dc16ae22d05aee6901145bcc574572660e42eb"))
    previous = json.loads(lzma.decompress(checked(earlier.DATA / "reports.json.xz", old["reports"])))
    archives = json.loads((earlier.PREVIOUS / "checks.json").read_bytes())["archives"]
    lines = iter(csv.reader(checked(DATA / "measurements.csv", meta["measurements"]).decode().splitlines()))
    require(next(lines) == "motion dm_side quantity B D C D_minus_B C_minus_D".split(), "heading")
    jobs = set()
    for group in GROUPS:
        prior = earlier_runs(group, previous, old["cases"], archives)
        records = {k: rows[group + "-" + k] for k in CLOCKS}
        require(len({r["opening"] for r in records.values()}) == 1, "initial states")
        if not group.startswith("drift-"):
            require(records["B"]["motion"][0]["first"] == records["D"]["motion"][0]["first"],
                    "first velocities")
        for label, row in records.items():
            key = group + "-" + label
            raw = check_case(group, label, meta["cases"][key], row, prior, jobs)
            if label in prior:
                require(sha(prior[label]) == previous[key]["trace"], "previous history")
            if replay:
                compare(row, measure(group, label, raw), key)
        if replay:
            compare_group(group, records)
        for field in ("gd", "total"):
            line = next(lines)
            require(line[:3] == [group.split("-")[0], "16" if group.endswith("d16") else "8", field],
                    "table labels")
            b, d, c = (records[k]["totals"][field] for k in "BDC")
            require(list(map(float, line[3:])) == [b, d, c, d-b, c-d], "contrasts")
    require(next(lines, None) is None and jobs == set(range(5420, 5456)), "coverage")
    print("18 cases, 36 runs, 72 force intervals, 8 earlier controls. Full replay", replay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    verify(parser.parse_args().replay)
