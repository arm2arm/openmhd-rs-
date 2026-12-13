"""Check recorded transport runs, including their original stationary controls."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import lzma
import numpy as np
from measure import HERE, KEYS, audit, check, frames_at_rest, require
from verify import DATA as PREVIOUS, PLATFORMS, base, compare, read as read_previous
from verify_archive import compare_records, sha

SOURCE = "46fb6a0b4171771a4133b1bb610bd6c0bc58d442"
DATA = PREVIOUS.parents[1]/"m4_pm_transport"/SOURCE[:10]


def read():
    index = json.loads((DATA/"index.json").read_bytes())
    require(index["source"] == SOURCE and list(index["cases"]) == KEYS, "release or cases")
    for name in ("run.py", "measure.py", "PLAN.md"):
        require(sha((HERE/name).read_bytes()) == index["scripts"][name], name)
    archive = DATA/"traces.xz"
    require(sha(archive.read_bytes()) == index["sha256"], "archive hash")
    ids = {index["reana_release"]}
    traces = {}
    with lzma.open(archive, "rb") as f:
        for key in KEYS:
            rows = index["cases"][key]
            ids.add(rows["reana"]["workflow"])
            for p in PLATFORMS:
                row = rows[p]
                require(row["status"] == 0 and row["rss_kib"] > 0 and row["seconds"] > 0,
                        "execution receipt")
                if "resume" in key:
                    mixed = key.replace("resume", "mixed")
                    require(row["trace"] == sha(traces[mixed, p]), "restart digest")
                    continue
                tag, system, size = f.readline().decode().split()
                require((tag, system) == (key, p) and 0 < int(size) < 10**7, "trace order")
                raw = f.read(int(size))
                require(len(raw) == int(size) and sha(raw) == row["trace"], "trace digest")
                traces[key, p] = raw
        require(f.read() == b"" and len(ids) == 15, "extra data or repeated workflow")
    return traces


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 25))
    args = parser.parse_args()
    traces = read()
    old = read_previous()
    for p in PLATFORMS:
        for mode in ("mixed", "fixed"):
            k = f"balanced-{mode}-8"
            compare(traces[k, p], old[k, p])
        compare(traces["transport-fixed-8", p], old["balanced-fixed-8", p])
        compare_records(base(traces["transport-off-8", p]), base(old["balanced-off-8", p]))
    del old
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {k:pool.submit(audit, k[0], raw) for k, raw in traces.items()}
        completed = {k:job.result() for k, job in jobs.items()}
    for p in PLATFORMS:
        a, b = (np.array([f["totals"] for f in completed["transport-"+m+"-8", p][0]["frames"]])
                for m in ("mixed", "equal"))
        completed["transport-mixed-8", p][0]["equal_clock"] = check(a-b, "equal clocks", 1e-9)
        for law in ("transport", "balanced"):
            rest = completed[law+"-mixed-8", p][1]
            for mode in ("plus", "minus"):
                diagnostics, shifted = completed[law+"-"+mode+"-8", p]
                diagnostics["boost"] = frames_at_rest(rest, shifted)
    results = {}
    for key in KEYS:
        if "resume" not in key:
            error = compare(*(traces[key, p] for p in PLATFORMS))
            results[key] = dict(platform_error=error,
                                **{p:completed[key, p][0] for p in PLATFORMS})
    print(json.dumps(results, allow_nan=False, indent=2))


if __name__ == "__main__":
    main()
