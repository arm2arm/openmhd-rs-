"""Check the frozen moving-wave archive. Use --replay to recompute the field comparisons."""
import argparse
import gzip
import json
import lzma
import math
from hashlib import sha256
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[5]
DATA = ROOT/"tests/reference/m3_moving_owners"
ORIGINAL = "c7d1683030aa7aaccc19a699b01ff4791c134394"
REVISED = "792f1e28e6b40f3b5a996d70d6b15b060e687b15"
GRID = (8, 16, 24, 32)
ROW = 26*8
LEGACY_RUNNER = "6eaf2780ce2c29dec855800a12e75cb06d0690fbc4eb44c2abbbed38a60468fa"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return sha256(raw).hexdigest()


def read(path, expected):
    data = path.read_bytes()
    require(sha(data) == expected, str(path))
    return data


def cases(n):
    yield f"n{n}-w4-rest", 4, "rest"
    yield f"n{n}-w8-rest", 8, "rest"
    if n <= 16:
        yield f"n{n}-w4-boost", 4, "boost"


def settings(meta, n, windows, frame):
    cfg = dict(source=meta["source"], binary=meta["binary"], n=n, windows=windows,
               frame=frame, workers=4 if n <= 16 else 8)
    raw = (json.dumps(cfg, indent=2, sort_keys=True)+"\n").encode()
    return cfg, sha(raw)


def check_stop(folder, meta):
    record = meta["runs"]["n32-w4-rest"]
    require(record["status"] == "failed" and record["plan"] == settings(meta, 32, 4, "rest")[1],
            "original failure")
    require(meta["runs"]["n32-w8-rest"] == {"status": "withheld"}, "dependent run")
    ticks = read(folder/"stopped-ticks.txt", record["ticks.txt"]).decode().splitlines()
    require(ticks[0] == "WAVE 32 4 rest" and len(ticks) == 7 and
            [r.split()[:2] for r in ticks[2:-1]] == [["TICK", str(k)] for k in range(1, 5)] and
            float(ticks[6].split()[1]) == 1/2048, "stopped interval")
    error = read(folder/"stopped-stderr.txt", record["stderr.txt"]).decode()
    require("UnclosedCell" in error and "counter: 0" in error and
            "relative: 1.1387743712450099e-12" in error, "stopped residual")
    prediction = meta["roundoff"]
    read(HERE/"roundoff.py", prediction["script"])
    rows = read(folder/"roundoff.txt", prediction["outputs"]["roundoff.txt"]["sha256"])
    lines = rows.decode().splitlines()
    data = [list(map(float, s.split())) for s in lines[:48]]
    require(len(lines) == 51 and [r[:2] for r in data] ==
            [[w, j] for w in (4, 8) for j in range(1, 4*w+1)], "roundoff coverage")
    require([i for i, row in enumerate(data, 1) if row[2] > 1e-12] == [5] and
            max(row[3] for row in data) < 1e-12, "roundoff prediction")


def check_report(meta, key, n, windows, frame, entry):
    cfg, plan = settings(meta, n, windows, frame)
    info = meta["runs"][key]
    r = entry["report"]
    require(info["status"] == "finished" and r["plan"] == plan and
            all(r[k] == v for k, v in cfg.items()), "case settings")
    raw = (json.dumps(r, sort_keys=True, allow_nan=False)+"\n").encode()
    outputs = info["outputs"]
    require(sha(raw) == outputs["outputs/measurement.json"]["sha256"], "measurement")
    require(sha(entry["ticks"].encode()) == r["ticks"] == outputs["outputs/ticks.txt"]["sha256"],
            "tick digest")
    require(len(r["states"]) == 5 and [p["time"] for p in r["states"]] ==
            [i/2048 for i in range(5)], "times")
    counts = r["counts"]
    require(counts["ticks"] == 4*windows and min(counts["minimum"]) > 0 and
            counts["gcl"] <= 1e-12 and counts["projection"] <= 1e-9 and
            max(counts["budget"]) <= 1e-10 and r["total_change"] <= 1e-10, "budgets")
    require(r["archive"]["initial"] <= 2e-12 and max(r["archive"].values()) <= 1e-10,
            "prior controls")


def catalogue(source):
    require(source in (ORIGINAL, REVISED), "revision")
    folder = DATA/source[:10]
    meta = json.loads((folder/"checks.json").read_bytes())
    original = source == ORIGINAL
    require(meta["source"] == source and meta["plan"] == sha((HERE/"PLAN.md").read_bytes()),
            "experiment")
    for group in (meta["inputs"], meta["preflight"]["files"]):
        for name, digest in group.items():
            path = ROOT/name
            if original and path == HERE/"run_case.py":
                require(digest == LEGACY_RUNNER, "original driver")
            else:
                read(path, digest)
    require(len(meta["preflight"]["tests"]) == (5 if original else 7), "preflight")
    for kind in (("workspace", "paired") if original else ("workspace", "paired", "mesh")):
        b = meta["builds"][kind]
        report = b["report"]
        require(report["source"] == source and report["passed"] and b["counts"][1] == 0,
                "build")
        require(len(report["commands"]) == 3 and all(c["status"] == 0 and
                c["sha"] == b["outputs"][f"outputs/log{i}.txt"]["sha256"]
                for i, c in enumerate(report["commands"])), "command logs")
    require(meta["builds"]["paired"]["report"]["binary_sha256"] == meta["binary"], "release")
    reports = json.loads(gzip.decompress(read(folder/"reports.json.gz", meta["reports"])))
    sizes = GRID[:-1] if original else GRID
    require(set(meta["grids"]) == set(map(str, sizes)) and
            set(meta["runs"]) == {key for n in GRID for key, *_ in cases(n)} and
            set(reports) == {key for n in sizes for key, *_ in cases(n)}, "campaign coverage")
    for n in sizes:
        require(meta["grids"][str(n)]["order"] == [k for k, *_ in cases(n)], "record order")
        for key, w, frame in cases(n):
            check_report(meta, key, n, w, frame, reports[key])
    if original:
        check_stop(folder, meta)
    else:
        stops = meta["loader_stops"]
        require(set(stops) == {"n8-w4-rest", "n16-w4-rest"} and
                all(x["status"] == 1 and x["tick_bytes"] == 0 and
                    x["reason"] == "missing GLIBC_2.35" and x["binary"] == meta["binary"]
                    for x in stops.values()), "pre-start loader failures")
        require(len(meta["builds"]["mesh"]["sweeps"]) >= 3, "missing mesh measurements")
    return meta, reports


def unpack(stream, n, keys):
    """Undo byte shuffling across the sequence of 26-double cell records."""
    size = 5*n**3*ROW
    require(len(stream) == size*len(keys), "cell byte count")
    width = len(stream)//ROW
    raw = bytearray(len(stream))
    for j in range(ROW):
        raw[j::ROW] = stream[j*width:(j+1)*width]
    return {key: memoryview(raw)[i*size:(i+1)*size] for i, key in enumerate(keys)}


def matching(actual, reference, label):
    if isinstance(actual, dict):
        require(actual.keys() == reference.keys(), label)
        for k, v in actual.items():
            matching(v, reference[k], f"{label}.{k}")
    elif isinstance(actual, list):
        require(len(actual) == len(reference), label)
        for i, v in enumerate(actual):
            matching(v, reference[i], f"{label}[{i}]")
    elif isinstance(actual, float):
        require(math.isclose(actual, reference, rel_tol=2e-12, abs_tol=2e-13), label)
    else:
        require(actual == reference, label)


def replay_grid(meta, reports, n):
    import numpy as np
    from replay import review

    folder = DATA/meta["source"][:10]
    blob = meta["grids"][str(n)]
    packed = read(folder/f"n{n}.xz", blob["sha256"])
    raw = unpack(lzma.decompress(packed), n, blob["order"])
    arrays = {}
    for key, w, frame in cases(n):
        info = reports[key]
        require(sha(raw[key]) == info["report"]["cells"], "native cells")
        measured = review(n, w, frame, info["ticks"], raw[key])
        expected = {k: v for k, v in info["report"].items()
                    if k not in ("source", "binary", "workers", "numpy", "seconds", "plan")}
        matching(measured, expected, key)
        arrays[key] = np.frombuffer(raw[key], dtype="<f8").reshape(5, n**3, 26)
    return arrays


def audit_grid(data, n):
    from pair import compare

    result = {}
    original = None
    for meta, records in data:
        if str(n) not in meta["grids"]:
            continue
        rows = replay_grid(meta, records, n)
        baseline = rows[f"n{n}-w4-rest"]
        tag = meta["source"][:10]
        result[tag] = dict(timesteps=compare(baseline, rows[f"n{n}-w8-rest"], n, kind="timesteps"))
        if n <= 16:
            result[tag]["boost"] = compare(baseline, rows[f"n{n}-w4-boost"], n, kind="boost")
        if original is not None:
            result["release"] = {k: compare(original[k], v, n, kind="release")
                                 for k, v in rows.items()}
        original = rows
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--original-only", action="store_true", help="Audit the stopped release alone")
    parser.add_argument("--replay", action="store_true", help="Recompute all metrics and pairs with NumPy")
    parser.add_argument("--grid", type=int, choices=GRID, help="Limit native cell reads to one size")
    args = parser.parse_args()
    sources = (ORIGINAL,) if args.original_only else (ORIGINAL, REVISED)
    data = [catalogue(source) for source in sources]
    sizes = (args.grid,) if args.grid else GRID
    result = {}
    for n in sizes:
        if args.replay:
            result[n] = audit_grid(data, n)
        else:
            for meta, _ in data:
                if str(n) in meta["grids"]:
                    read(DATA/meta["source"][:10]/f"n{n}.xz", meta["grids"][str(n)]["sha256"])
    print(json.dumps(dict(completed=[len(r) for _, r in data], original_failed=1,
                          original_withheld=1, comparisons=result), sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main()
