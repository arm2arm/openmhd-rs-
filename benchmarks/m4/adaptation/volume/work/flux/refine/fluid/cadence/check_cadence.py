"""Check the frozen fixed-cadence comparison, optionally replay every interval."""
import argparse
import csv
import json
import lzma
from pathlib import Path
import re
import sys
import tarfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from review import DATA as PREVIOUS, compare, require, sha, summary

SOURCE = "526debbfc16dd17f9c4b1ab9eb7e4428da96dd75"
BINARY = "f020f574bb56d890d99e60b60c9a622926193f07460083e9fd0933901851129c"
DATA = PREVIOUS.parent / SOURCE[:10]
GROUPS = tuple(f"{motion}-spectral-g8p16{sample}"
               for motion in ("drift", "fluid") for sample in ("", "d16"))
CLOCKS = {"A": (1, 2), "B": (2, 1), "C": (2, 2)}


def checked(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, path.name)
    return data


def histories(group, records, cases, archives):
    """Reuse the earlier physical rows. Keep both builds' MATCH records."""
    name = group.split("-")[0] + ("-d16" if group.endswith("d16") else "-d8")
    path = PREVIOUS / (name + ".tar.xz")
    checked(path, archives[name])
    with tarfile.open(path, "r:xz") as archive:
        for label in "AC":
            key = group + "-" + label
            case, row = cases[key], records[label]
            prefix = f'{row["case"]}-{row["level"]}/'
            earlier = archive.extractfile(prefix + "trace.txt").read()
            before = json.load(archive.extractfile(prefix + "report.json"))
            require(sha(earlier) == case["earlier_trace"] == before["trace"]
                    and before["digest"] == case["earlier_digest"], key + " previous run")
            body, mark, digest = earlier.rpartition(b"\nMATCH ")
            require(mark and digest == (before["digest"] + "\n").encode(), "old checkpoint")
            # Only the printed digest line is build-specific. Check the
            # reconstructed text against both new raw output hashes below.
            yield label, body + mark + (row["digest"] + "\n").encode()
    packed = checked(DATA / (group + ".txt.xz"), cases[group + "-B"]["packed_sha256"])
    yield "B", lzma.decompress(packed)


def check_run(group, label, case, row, trace, jobs):
    key = group + "-" + label
    level, windows = CLOCKS[label]
    method = group + f"-sub{windows}"
    require((row["case"], row["level"], row["schedule"]) == (method, level, label)
            and row["windows"] == 2 * level * windows, key + " clock")
    require(len(case["runs"]) == 2 and row["trace"] == sha(trace), key + " output")
    for run in case["runs"]:
        require(run["job"] not in jobs and 0 < run["seconds"] < 1200
                and run["sha256"] == row["trace"], key + " repeat")
        jobs.add(run["job"])
    require(trace.startswith(f"WAVE {method} {level} ".encode())
            and re.fullmatch("[0-9a-f]{64}", row["digest"])
            and trace.endswith(("MATCH " + row["digest"] + "\n").encode()), key + " identity")
    body, resumed = trace.split(b"\nRESUME\n")
    start = body.index(f"SAMPLE {level} 0 ".encode())
    stop = body.index(f"ENDPOINT {2 * level} ".encode())
    require(body[start:stop] == resumed.rsplit(b"MATCH ", 1)[0], key + " restart")
    initial = body.split(b"\n", 1)[1].split(b"\nSAMPLE 0 1 ", 1)[0]
    require(sha(initial) == row["opening"], key + " initial state")
    require(len(row["motion"]) == (2 * level if group.startswith("fluid") else 0)
            and len(row["intervals"]) == 2 * level and len(row["divergence"]) == 3, key + " coverage")
    values = summary(row)
    require(row["entropy_decreases"] == 0 and values["min_entropy_change"] >= -1e-10
            and values["max_error"] <= 1e-10 and values["max_divergence"] <= 1e-10
            and values["max_slab_error"] <= 1e-12, key + " physical gates")
    for field, total in row["totals"].items():
        value = 0.0
        for interval in row["intervals"]:
            value += interval[field]
        require(total == value, key + " " + field)


def check(replay):
    if replay:
        from cadence import compare_group, measure

    meta = json.loads((DATA / "checks.json").read_bytes())
    require(meta["source"] == SOURCE and meta["binary"] == BINARY
            and (meta["threads"], meta["blas_threads"]) == (4, 1), "build")
    for name in ("PLAN.md", "cadence.py", "run.py", "test_cadence.py"):
        checked(HERE / name, meta["inputs"][name])
    rows = json.loads(lzma.decompress(checked(DATA / "reports.json.xz", meta["reports"])))
    require(set(rows) == set(meta["cases"]) == {g + "-" + s for g in GROUPS for s in CLOCKS},
            "all comparisons")
    previous = json.loads((PREVIOUS / "checks.json").read_bytes())
    table = checked(DATA / "measurements.csv", meta["measurements"])
    lines = iter(csv.reader(table.decode().splitlines()))
    require(next(lines) == "motion,dm_side,quantity,A,B,C,B_minus_A,C_minus_B".split(","), "table")
    jobs = set()
    for group in GROUPS:
        records = {s: rows[group + "-" + s] for s in CLOCKS}
        require(len({r["opening"] for r in records.values()}) == 1, "same initial state")
        for label, raw in histories(group, records, meta["cases"], previous["archives"]):
            key = group + "-" + label
            check_run(group, label, meta["cases"][key], records[label], raw, jobs)
            if replay:
                compare(records[label], measure(group, label, raw), key)
        if replay:
            compare_group(records)
        for field in ("gd", "total"):
            line = next(lines)
            require(line[:3] == [group.split("-")[0], "16" if group.endswith("d16") else "8", field],
                    "table labels")
            a, b, c = (records[s]["totals"][field] for s in "ABC")
            require(list(map(float, line[3:])) == [a, b, c, b - a, c - b], "contrast")
    require(next(lines, None) is None and len(jobs) == 24, "coverage")
    print("12 cases, 24 runs, 40 force intervals, 8 earlier controls. Full replay", replay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", action="store_true")
    check(parser.parse_args().replay)
