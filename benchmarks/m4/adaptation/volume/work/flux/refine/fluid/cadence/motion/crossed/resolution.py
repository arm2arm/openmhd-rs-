"""Audit two-worker-repeat groups and tabulate magnetic errors at equal times."""
import argparse
import csv
import gzip
from hashlib import sha256
from itertools import product
import json
from math import isfinite, log2
from pathlib import Path
import sys

CASES = list(product(("fixed", "advect", "fluid"), ("fast", "mixed"), ("off", "live")))
OPERATORS = ("cell_ls", "face_mean", "face_limited")
NORMS = ("div", "l1", "l2")
SIDES = (8, 16, 32)


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    h = sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024*1024), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(record, side, case, subdivisions):
    require(record["case"] == list(case), "case identity")
    motion, clock, force = case
    fast = clock == "fast"
    windows = record["windows"]
    require(len(windows) == 4*subdivisions, "duration")
    scheduled = [2 if fast else 4, 0 if fast else 2*side**3,
                 2*side**3 if fast else 3*side**3//2, int(motion != "fixed")]
    for row in windows:
        require(row[:4] == scheduled and len(row) == 5 and isfinite(row[4])
                and (row[4] == 0) == (force == "off"), "clock or force mismatch")
    require(0 <= record["exact_flux"] <= 1e-14 and
            0 <= record["manufactured_replay_error"] <= 1e-12, "manufactured replay")
    require(len(record["frames"]) == 5, "snapshot count")
    for step, frame in enumerate(record["frames"]):
        require(frame["step"] == step and 0 <= frame["mean_error"] <= 1e-12
                and 0 <= frame["replay_error"] <= 1e-12
                and 0 <= frame["compatible_div"] <= 1e-12, "magnetic replay")
        for key in NORMS:
            require(len(frame[key]) == 3 and all(isfinite(x) and x >= 0 for x in frame[key]),
                    "invalid magnetic norm")
        for lo, mid, hi in zip(frame["l1"], frame["l2"], frame["div"]):
            require(lo <= mid+1e-14 and mid <= hi+1e-14, "norm ordering")
        require(frame["passes"] == (max(frame["div"]) <= 1e-10), "magnetic threshold")


def read_pair(root, side, case, subdivisions):
    reports, ids = [], []
    for repeat in (1, 2):
        folder = root/f"{side}-{'-'.join(case)}-{repeat}"
        job, n, threads, motion, clock, force, rep = (folder/"job").read_text().split()
        require(job.isdigit() and (int(n), motion, clock, force, int(rep)) ==
                (side, *case, repeat), "job identity")
        require(int(threads) == (6 if subdivisions == 1 and side == 32 else 4), "CPU count")
        ids.append(job)
        trace = digest(folder/"trace")
        err = (folder/"err").read_text().splitlines()
        if err:
            require(err[0].startswith('Error: "induction schedule at 1:') or
                    err[0] == 'Error: "plane reference left the requested gas clock"',
                    "unexpected run failure")
            require(not (folder/"results.json").exists(), "partial result")
            reports.append(dict(trace=trace, failure=err[0]))
            continue
        sums = dict(line.split()[::-1] for line in (folder/"output.sha256").read_text().splitlines())
        require(set(sums) == {"trace", "results.json", "err", "job"} and sums["trace"] == trace
                and all(digest(folder/k) == sums[k] for k in ("results.json", "err", "job")),
                "changed evidence")
        record = json.loads((folder/"results.json").read_bytes())
        require(record["trace"] == trace, "wrong magnetic trace")
        validate(record, side, case, subdivisions)
        reports.append(record)
    require(ids[0] != ids[1] and reports[0] == reports[1], "repeated trajectory differs")
    return dict(jobs=ids, **reports[0])


def collect(original, sub4):
    evidence = {}
    seen = set()
    for subdivisions, root in ((1, original), (4, sub4)):
        series = evidence[str(subdivisions)] = {}
        for case in CASES:
            arm = series["-".join(case)] = {}
            for side in SIDES:
                row = read_pair(root, side, case, subdivisions)
                require(not seen.intersection(row["jobs"]), "duplicate job")
                seen.update(row["jobs"])
                arm[str(side)] = row
                if "failure" in row:
                    break
    return evidence


def rows(evidence):
    for sub in ("1", "4"):
        series = evidence[sub]
        require(set(series) == {"-".join(c) for c in CASES}, "missing comparison")
        for case in CASES:
            arm = series["-".join(case)]
            previous = None
            for side in SIDES:
                record = arm[str(side)]
                if "failure" in record:
                    require(not any(str(n) in arm for n in SIDES if n > side), "failed dependency")
                    break
                validate(record, side, case, int(sub))
                for i, current in enumerate(record["frames"][1:], 1):
                    for op, operator in enumerate(OPERATORS):
                        row = [sub, *case, side, i/512, operator, current["passes"]]
                        for name in NORMS:
                            value = current[name][op]
                            last = previous["frames"][i][name][op] if previous else None
                            order = log2(last/value) if last and value else ""
                            row.extend([value, order])
                        yield row
                previous = record


def write_csv(evidence, stream):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["subdivisions", "motion", "clock", "force", "gas_side", "time", "operator",
                     "all_maxima_pass", "max", "order_max", "l1", "order_l1", "l2", "order_l2"])
    writer.writerows(rows(evidence))


def encode(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False)+"\n").encode()


def read_report(path):
    data = path.read_bytes()
    return json.loads(gzip.decompress(data) if path.suffix == ".gz" else data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", nargs=2, type=Path, metavar=("ORIGINAL", "SUB4"))
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    if args.collect:
        data = collect(*args.collect)
        raw = encode(data)
        args.report.write_bytes(gzip.compress(raw, mtime=0) if args.report.suffix == ".gz" else raw)
    write_csv(read_report(args.report), sys.stdout)
