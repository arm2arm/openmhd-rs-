"""Read the pinned archive, or validate and summarize complete paired launches."""
from collections import Counter
import csv
import json
from pathlib import Path
import re
import statistics
import sys

from capture import BASE, FLAGS, LAYOUTS, THREADS, inputs, launcher, order, sha
from records import MACRO, STEPS, add, balance, breakdown, checkpoint, equal, log, require


def archive():
    path = Path(__file__).resolve().parents[1] / "layouts.tsv"
    require(sha(path.read_bytes()) == "3f9187542378837c1bc0d5be636d71993283b43112579a424ac136e05b1555b4",
            "expected the unmodified #509/#510 table")
    rows = {}
    with path.open() as stream:
        for record in csv.DictReader(stream, delimiter="\t"):
            if record["ranks_per_node"] == "4":
                add(rows, (int(record["cells_per_side"]), int(record["nodes"])), record)
    print("| N | Archived build | Iterations | 4 nodes (s) | 8 nodes (s) | Ratio | 8 launches (core h) |")
    print("|---:|---|---:|---:|---:|---:|---:|")
    for n in (64, 128):
        pair = [rows[n, nodes] for nodes in (4, 8)]
        revision, iterations, _ = [equal([r[k] for r in pair], k)
                                   for k in ("revision", "iterations", "sha256")]
        a, b = [float(r["seconds"]) for r in pair]
        print(f"| {n} | {revision} | {iterations} | {a:.3f} | {b:.3f} | {a/b:.3f} "
              f"| {8*(192*a + 384*b)/3600:.2f} |")


def read(path):
    def unique(pairs):
        obj = {}
        for k, v in pairs:
            add(obj, k, v)
        return obj
    return json.loads(path.read_text(), object_pairs_hook=unique)


def contents(path, expected):
    require({p.name for p in path.iterdir()} == set(expected), f"missing or extra files in {path}")


def builds(root, revision):
    require(re.fullmatch("[0-9a-f]{40}", revision) and revision != BASE, "specify profile SHA")
    result = {}
    for role, commit in (("A", BASE), ("B", revision)):
        build = read(root / role / "build.json")
        features = "large-geometry-budget" + (",wave-profile" if role == "B" else "")
        binary = sha((root / role / "moving-wave-mpi").read_bytes())
        require(build["revision"] == commit and build["features"] == features
                and build["flags"] == FLAGS and build["binary"] == binary
                and "Open MPI" in build["mpi"] and build["rustc"].startswith("rustc 1.101.0 ")
                and "host: x86_64-unknown-linux" in build["rustc"]
                and build["command"] == ["cargo", "build", "--release", "--locked", "--manifest-path",
                    "apps/openmhd-mpi/Cargo.toml", "--example", "moving-wave-mpi", "--features", features],
                "wrong build")
        result[role] = build
    for key in ("mpi", "rustc"):
        equal([b[key] for b in result.values()], key)
    require(result["A"]["binary"] != result["B"]["binary"], "identical executables")
    return result


def summary(values):
    return dict(median=statistics.median(values), maximum=max(values),
                slowest_rank=values.index(max(values)))


def stage_table(traces, windows):
    rows = breakdown(traces, windows)
    wall = [sum(row.values()) for row in rows]
    slowest = wall.index(max(wall))
    stages = {}
    for key in sorted(set().union(*rows)):
        values = [row[key] / 1e9 for row in rows]
        stages[key] = dict(**summary(values), on_slowest=values[slowest])
    solve = [sum(peaks[w, "inclusive_solve_ns"] for w in windows) / 1e9
             for _, peaks, _, _ in traces]
    return dict(total=summary([v / 1e9 for v in wall]), seconds=stages,
                inclusive_solve_seconds=solve)


def placement(metadata, n):
    seen = set()
    for r, item in enumerate(metadata):
        cpus = item["cpus"]
        physical = item["physical"]
        online = [tuple(k) for k in item["online"]]
        sockets = Counter(k[0] for k in online)
        require(item["host"] and item["model"] and item["rank"] == r
                and type(item["rss"]) is int and item["rss"] > 0 and item["threads"] == THREADS
                and len(set(cpus)) == len(cpus) == len(physical) == (3 if n == 16 else 12)
                and len(online) == len(set(online))
                and (n == 16 or sorted(sockets.values()) == [24, 24]), "invalid hardware or binding")
        for core in physical:
            key = item["host"], tuple(core)
            require(tuple(core) in online and key not in seen, "overlapping rank affinity")
            seen.add(key)
    counts = Counter(item["host"] for item in metadata)
    require(set(counts.values()) == {len(metadata) if n == 16 else 4}, "ranks per node")
    equal([m["model"] for m in metadata], "processor")
    return [{k: m[k] for k in ("host", "model", "cpus", "physical", "online")} for m in metadata]


def launch(dest, pair, n, p, role, build):
    contents(dest, ["state.bin", "run.json"] + [f"{r}.{suffix}" for r in range(p)
                                                for suffix in ("json", "log")])
    run = read(dest / "run.json")
    start, stop = run["start"], run["stop"]
    require(type(start) is int and type(stop) is int and 0 < start < stop and run == dict(
        role=role, repeat=pair, ranks=p, n=n, start=start, stop=stop, launcher=launcher(n, p),
        threads=THREADS, binary=build["binary"], mpi=build["mpi"], input=sha(inputs(n).encode())),
        "wrong launch")
    metadata = [read(dest / f"{r}.json") for r in range(p)]
    binding = placement(metadata, n)
    science, durations, traces = [], [], []
    host_rss = Counter()
    for r, item in enumerate(metadata):
        raw = (dest / f"{r}.log").read_bytes()
        require(item["log"] == sha(raw), "rank log digest")
        values, seconds, trace = log(raw.decode(), n, r, p, role == "B")
        science.append(values)
        durations.append(seconds)
        host_rss[item["host"]] += item["rss"]
        if trace is not None:
            traces.append(trace)
    state = checkpoint(dest / "state.bin", n, run["binary"])
    rss = [m["rss"] for m in metadata]
    wall = (stop - start) / 1e9
    require(max(durations) <= wall + 0.0005, "invalid wall")
    data = dict(role=role, pair=pair, wall=wall, macro=max(durations), ranks=durations,
                state=state, rss=rss, mean_rss=statistics.mean(rss), max_rss=max(rss),
                node_peak_sum=dict(host_rss), worst_node_upper=max(host_rss.values()))
    if traces:
        balance(traces)
        windows = dict(startup=[0], opening=[1], macro=MACRO, diagnostics=[12], checkpoint=[13],
                       driver=range(14))
        data["stages"] = {name: stage_table(traces, subset) for name, subset in windows.items()}
        data["legacy_solve_seconds"] = [peaks.get((0, "legacy_solve_seconds"))
                                        for _, peaks, _, _ in traces]
        data["work"] = [[{key: v for (w, key), v in peaks.items() if w == step}
                         for step in STEPS] for _, peaks, _, _ in traces]
        data["rank_peak_arrays"] = []
        data["payload_sent"] = []
        data["mpi_calls"] = []
        for _, peaks, peers, calls in traces:
            counts = Counter()
            for (w, stage, caller), k in calls.items():
                if w in MACRO and stage.startswith("mpi_"):
                    counts[f"{stage}/{caller}"] += k
            data["mpi_calls"].append(dict(counts))
            arrays = {}
            sent = Counter()
            for (_, key), value in peaks.items():
                if "." in key:
                    arrays[key] = max(value, arrays.get(key, 0))
            data["rank_peak_arrays"].append(arrays)
            for (w, op, caller, _), (_, _, x, _) in peers.items():
                if w in MACRO:
                    sent[f"{op}/{caller}"] += x
            data["payload_sent"].append(dict(sent))
    return data, binding, equal(science, "rank science"), start, stop


def overhead(pairs, field):
    a = [pair["A"][field] for pair in pairs]
    b = [pair["B"][field] for pair in pairs]
    change = [y - x for x, y in zip(a, b)]
    ratios = [y / x for x, y in zip(a, b)]
    def describe(xs):
        return dict(values=xs, median=statistics.median(xs), minimum=min(xs), maximum=max(xs))
    return dict(A=describe(a), B=describe(b), delta=describe(change), ratio=describe(ratios),
                noise_seconds=max(max(a) - min(a), abs(statistics.median(change))))


def reduce(root, revision, parity):
    build = builds(root, revision)
    reference = {}
    whole = {}
    results = {}
    layouts = LAYOUTS[:3] if parity else LAYOUTS
    names = {p.name for p in root.iterdir()}
    required = {"A", "B"} | {f"{n}-{p}" for n, p in layouts}
    require(required <= names <= ({"A", "B"} | {f"{n}-{p}" for n, p in LAYOUTS}),
            "missing or extra layout")
    for n, p in layouts:
        key = f"{n}-{p}"
        contents(root / key, map(str, range(len(order(n)))))
        pairs = []
        previous = 0
        binding = None
        for i, sequence in enumerate(order(n)):
            folder = root / key / str(i)
            contents(folder, "AB")
            pair = {}
            for role in sequence:
                data, current, science, start, stop = launch(folder / role, i, n, p, role, build[role])
                require(start >= previous, "out-of-order pair")
                previous = stop
                if binding is None:
                    binding = current
                require(current == binding, "changed placement")
                record = science, data["state"]["science"], current[0]["model"]
                require(reference.setdefault(n, record) == record, "physics or CPU mismatch")
                digest = data["state"]["whole"]
                require(whole.setdefault((role, n), digest) == digest, "whole checkpoint mismatch")
                pair[role] = data
            pairs.append(pair)
        results[key] = dict(runs=pairs, science=reference[n][0])
        if n != 16:
            results[key]["overhead"] = {field: overhead(pairs[1:], field) for field in ("macro", "wall")}
    return dict(builds=build, layouts=results, removable_seconds=None)


if __name__ == "__main__":
    if sys.argv[1:] == ["archive"]:
        archive()
    elif len(sys.argv) == 4 and sys.argv[1] in ("parity", "campaign"):
        print(json.dumps(reduce(Path(sys.argv[2]), sys.argv[3], sys.argv[1] == "parity"),
                         indent=2, allow_nan=False))
    else:
        sys.exit("archive | parity ROOT PROFILE_SHA | campaign ROOT PROFILE_SHA")
