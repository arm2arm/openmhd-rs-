"""Replay both grid experiments, their transport controls and all midpoint restarts."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import lzma
from run import SOURCE, KEYS, sha
from measure_grid import HERE, analyze, compare_cases
from check import DATA as PREVIOUS, PLATFORMS, compare, read as old_traces
from sample import require

DATA = PREVIOUS.parents[1]/"m4_pm_grid"/SOURCE[:10]


def read():
    index = json.loads((DATA/"index.json").read_bytes())
    require(index["source"] == SOURCE and list(index["cases"]) == KEYS, "release or cases")
    for name in ("run.py", "measure_grid.py", "budget.py", "PLAN.md"):
        require(sha((HERE/name).read_bytes()) == index["scripts"][name], name)
    archive = DATA/"traces.xz"
    require(sha(archive.read_bytes()) == index["sha256"], "packed trace hash")
    ids = {index["reana_release"]}
    traces = {}
    with lzma.open(archive, "rb") as f:
        for key in KEYS:
            rows = index["cases"][key]
            ids.add(rows["reana"]["workflow"])
            law, mode, n = key.split("-")
            for platform in PLATFORMS:
                row = rows[platform]
                require(row["status"] == 0 and row["rss_kib"] > 0 and row["seconds"] > 0,
                        "execution receipt")
                if mode.startswith("re"):
                    expected = f"{law}-{mode[2:]}-{n}"
                    require(row["trace"] == sha(traces[expected, platform]), "restart digest")
                    continue
                tag, system, size = f.readline().decode().split()
                require((tag, system) == (key, platform) and 0 < int(size) < 10**7, "trace order")
                raw = f.read(int(size))
                require(len(raw) == int(size) and sha(raw) == row["trace"], "trace digest")
                traces[key, platform] = raw
        require(f.read() == b"" and len(ids) == len(KEYS)+1, "extra data or repeated workflow")
    return traces


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=1, choices=range(1, 31))
    args = parser.parse_args()
    traces = read()
    old = old_traces()
    controls = {k:compare(raw, old[k]) for k, raw in traces.items() if k[0].startswith("transport-")}
    del old
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {k:pool.submit(analyze, k[0], raw) for k, raw in traces.items()}
        scores = {p:compare_cases({k:v.result() for (k,system),v in jobs.items() if system == p})
                  for p in PLATFORMS}
    results = {}
    for key in scores["slurm"]:
        error = compare(*(traces[key,p] for p in PLATFORMS))
        result = dict(platform_error=error, **{p:scores[p][key] for p in PLATFORMS})
        if key.startswith("transport-"):
            result["control_error"] = max(controls[key,p] for p in PLATFORMS)
        results[key] = result
    print(json.dumps(results, allow_nan=False, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
