"""Verify the paired runs and replay the adaptive gas and particle controls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import lzma
from pathlib import Path
import numpy as np
from active import review
from frozen import REFERENCE, check, require
from verify_archive import KEYS, PLATFORMS, compare_records, read_archive, sha

HERE = Path(__file__).resolve().parent
DATA = REFERENCE.parents[1]/"m4_pm_remap/a555f1fc6c"
LAWS = ("balanced", "sites")
CASES = tuple(law+"-"+k for law in LAWS for k in KEYS)
MODEL = (b"MODEL ", b"FACTORS ", b"FORCE ", b"SITE ")


def read():
    index = json.loads((DATA/"index.json").read_bytes())
    require(index["source"] == "a555f1fc6ca95e471f43359792c676ae048351d0" and
            tuple(index["cases"]) == CASES, "remap release or cases")
    for name in ("run.py", "frozen.py", "active.py", "translation.py", "PLAN.md", "TRANSLATION.md"):
        require(sha((HERE/name).read_bytes()) == index["scripts"][name], name)
    archive = DATA/"traces.xz"
    require(sha(archive.read_bytes()) == index["sha256"], "packed trace hash")
    ids = {index["reana_release"]}
    traces = {}
    with lzma.open(archive, "rb") as f:
        for key in CASES:
            row = index["cases"][key]
            ids.add(row["reana"]["workflow"])
            for p in PLATFORMS:
                receipt = row[p]
                require(receipt["status"] == 0 and receipt["rss_kib"] > 0 and
                        receipt["seconds"] > 0, "execution receipt")
                if "resume" in key:
                    mixed = key.replace("resume", "mixed")
                    require(receipt["trace"] == sha(traces[mixed, p]), "restart digest")
                    continue
                tag, system, size = f.readline().decode().split()
                require((tag, system) == (key, p) and 0 < int(size) < 10**7, "trace order")
                raw = f.read(int(size))
                require(len(raw) == int(size) and sha(raw) == receipt["trace"], "trace digest")
                traces[key, p] = raw
        require(f.read() == b"" and len(ids) == 15, "unexpected data or repeated workflow")
    return traces


def base(raw):
    return b"\n".join(line for line in raw.splitlines() if not line.startswith(MODEL))


def compare(a, b):
    # The original comparison aligns sparse columns by node and skips
    # native checkpoint hashes, which are only compared within a build.
    error = compare_records(base(a), base(b))
    def fields(data):
        return [r.split() for r in data.splitlines() if r.startswith(MODEL)]
    for x, y in zip(fields(a), fields(b), strict=True):
        require(x[0] == y[0] and len(x) == len(y), "force record")
        d = np.array(x[1:], float)-np.array(y[1:], float)
        if x[0] == b"SITE":
            d[1:] -= np.round(d[1:])
        error = max(error, check(d, "platform difference"))
    return error


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 25))
    args = parser.parse_args()
    traces = read()
    fixed = read_archive(REFERENCE)
    for p in PLATFORMS:
        compare_records(base(traces["balanced-fixed-8", p]), fixed["fixed-8", p][0])
        compare_records(base(traces["balanced-off-8", p]), fixed["off-8", p][0])
        compare_records(base(traces["sites-off-8", p]), fixed["off-8", p][0])
    del fixed
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {k:pool.submit(review, k[0], raw) for k, raw in traces.items()}
        reports = {k:job.result() for k, job in jobs.items()}
    results = {}
    for key in CASES:
        if "resume" in key:
            continue
        error = compare(*(traces[key, p] for p in PLATFORMS))
        results[key] = dict(platform_error=error, **{p:reports[key, p] for p in PLATFORMS})
    for law in LAWS:
        for p in PLATFORMS:
            a, b = (np.array([f["totals"] for f in reports[law+"-"+m+"-8", p]["frames"]])
                    for m in ("mixed", "equal"))
            results[law+"-mixed-8"][p]["equal_clock"] = check(a-b, "clock agreement", 1e-9)
    print(json.dumps(results, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
