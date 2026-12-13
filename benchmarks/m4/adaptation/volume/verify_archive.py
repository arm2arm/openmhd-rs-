"""Replay both platforms. Limit BLAS to one thread per process."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
import lzma
import math
from pathlib import Path
import numpy as np
from review import review
from sample import require, peak

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[3]/"tests/reference/m4_volume_cic/0971eb5da1"
PLATFORMS = ("slurm", "reana")
KEYS = ("mixed-8", "resume-8", "equal-8", "off-8", "fixed-8", "mixed-4", "mixed-16")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_archive(path):
    index = json.loads((path/"index.json").read_bytes())
    require(index["source"].startswith(path.name) and tuple(index["cases"]) == KEYS, "source or cases")
    for name in ("run.py", "sample.py", "review.py", "overlap.py"):
        require(sha((HERE/name).read_bytes()) == index["scripts"][name], "review sources")
    ids = {run["reana"][k] for run in index["cases"].values() for k in ("workflow", "review")}
    require(len(ids) == 14 and index["reana_release"] not in ids, "workflow identities")
    data = (path/"traces.xz").read_bytes()
    require(sha(data) == index["sha256"], "archive digest")
    traces = {}
    with lzma.open(path/"traces.xz", "rb") as f:
        for key in KEYS:
            for platform in PLATFORMS:
                row = index["cases"][key][platform]
                require(row["status"] == 0, "process status")
                if key == "resume-8":
                    # The execution receipts were independent. Only one copy
                    # of the identical bytes is stored in this archive.
                    require(row["trace"] == index["cases"]["mixed-8"][platform]["trace"],
                            "restart digest")
                    continue
                tag, system, size = f.readline().decode().split()
                require((tag, system) == (key, platform) and 0 < int(size) < 10**7, "trace order")
                raw = f.read(int(size))
                require(sha(raw) == row["trace"], "trace digest")
                n = int(f.readline())
                require(0 < n < 100_000, "measurement size")
                measured = json.loads(f.read(n))
                require(measured["trace"] == row["trace"], "report identity")
                traces[key, platform] = raw, measured
        require(f.read() == b"", "unexpected trailing data")
    return traces


def close(a, b):
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(close(x, y) for x, y in zip(a, b))
    if type(a) is float:
        return math.isclose(a, b, rel_tol=1e-10, abs_tol=1e-12)
    return type(a) is type(b) and a == b


def compare_records(raw, other):
    """Match every physical line. Align sparse rows by node, including roundoff zeros."""
    a, b = raw.splitlines(), other.splitlines()
    require(len(a) == len(b), "trace lengths")
    maximum = 0.
    for left, right in zip(a, b):
        if left == right:
            continue
        x, y = left.split(), right.split()
        require(x[0] == y[0], "record types")
        if x[0] == b"HASH":
            continue  # the native checkpoint binds the binary
        if x[0] == b"ROW":
            u, v = ({int(i): float(w) for i, w in zip(row[1::2], row[2::2])} for row in (x, y))
            delta = max(abs(u.get(i, 0.)-v.get(i, 0.)) for i in u.keys() | v.keys())
        else:
            require(len(x) == len(y), "column count")
            start = {b"GAS": 4, b"DM": 2, b"FRAME": 7, b"KDK": 3, b"FACE": 1}[x[0]]
            require(x[:3 if x[0] == b"GAS" else start] == y[:3 if x[0] == b"GAS" else start],
                    "owner or clock")
            delta = max(abs(float(p)-float(q)) for p, q in zip(x[start:], y[start:]))
        require(math.isfinite(delta) and delta <= 1e-10, "cross-platform state")
        maximum = max(maximum, delta)
    return maximum


def replay(item):
    (key, platform), (raw, expected) = item
    mode, side = key.split("-")
    result = review(raw, mode, int(side))
    require(close(expected, result), (key, platform, "recomputed report"))
    require(result["spatial_pass"], (key, platform, "refined force comparison"))
    return (key, platform), result


def summarize(traces, results):
    for platform in PLATFORMS:
        a, b = (np.array([f["totals"] for f in results[k, platform]["frames"]])
                for k in ("mixed-8", "equal-8"))
        require(peak(a-b) <= 1e-9, "equal clocks")
        print(platform, "equal-clock maximum", peak(a-b))
    for k in KEYS:
        if k == "resume-8":
            continue
        err = compare_records(*(traces[k, p][0] for p in PLATFORMS))
        x = results[k, "slurm"]
        print(k, "cross-platform", err, "finest gas/DM", x["rms"]["256"][:2],
              "max edit", max(abs(b["jump"]) for b in x["budgets"]))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    require(1 <= args.workers <= 12, "one worker per independent trace at most")
    traces = read_archive(REFERENCE)
    with ProcessPoolExecutor(args.workers) as pool:
        results = dict(pool.map(replay, traces.items()))
    summarize(traces, results)
    print("Verified 14 run digests, including two byte-exact restarts")


if __name__ == "__main__":
    main()
