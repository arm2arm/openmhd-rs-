"""Recheck the raw 16³ files and reduce repeated two-node measurements."""
import gzip
import json
from pathlib import Path
import re
from statistics import median
import sys

from incident_scale import (CASES, LAYOUTS, TRIALS, SUPPORT_SOURCE, capture, compare, measure,
                            order, require, sha)


def collect(base):
    jobs = {}
    build = int((base/"build.job").read_text())
    lanes = {}
    for line in (base/"scale.jobs").read_text().splitlines():
        key, case, trial, parent, previous = line.split()
        if case == "s16":
            require(previous == parent, "serial build")
        else:
            lane = (LAYOUTS.index(case)+int(trial)) % 2
            require(previous == lanes.get(lane, parent), "overlapping launch sequence")
            lanes[lane] = key
        name = f"{case}-{trial}"
        require(name not in jobs, "duplicate job")
        require((base/f"scale-{key}.log").read_text().splitlines()[-1] == f"COMPLETE {key}",
                "missing Slurm completion")
        folder = base/f"scale-{key}"
        run = json.loads((folder/"run.json").read_bytes())
        require(run["job"] == int(key) and run["case"] == case and run["trial"] == int(trial)
                and run["binary"] == sha(base/"driver") and run["affinity"] == sha(base/"affinity.py")
                and run["inputs"] == sha(base/"scale.sha256") and run["source"] == SUPPORT_SOURCE
                and run["runner"] == sha(base/"incident_scale.py")
                and run["toolchain"] == (base/"toolchain").read_text().splitlines(), "job identity")
        require(int(parent) == (build if case == "s16" else run["serial"]), "Slurm dependency")
        hosts = {}
        for tag, part in run["runs"].items():
            require(sha(folder/tag) == part["checkpoint"], "changed native file")
            require(part["reports"] == [capture(folder, tag, i, hosts) for i in range(part["ranks"])],
                    "changed rank evidence")
            if case != "s16":
                baseline = base/f"scale-{parent}"/"serial"
                require(baseline.read_bytes() == (folder/tag).read_bytes(), "changed serial image")
        jobs[name] = run
    return jobs


def summarize(jobs, runner, inputs):
    matrix = [("s16", 0)] + [(c, i) for c in LAYOUTS for i in TRIALS]
    require(set(jobs) == {f"{c}-{i}" for c, i in matrix}
            and len({j["job"] for j in jobs.values()}) == len(matrix), "job coverage")
    root = jobs["s16-0"]
    require(all(re.fullmatch("[a-f0-9]{64}", root[k]) for k in ("runner", "binary", "affinity", "inputs")),
            "required hashes")
    result = {}
    for case, trial in matrix:
        job = jobs[f"{case}-{trial}"]
        require(job["case"] == case and job["trial"] == trial and job["runner"] == runner
                and job["inputs"] == inputs and job["source"] == SUPPORT_SOURCE
                and all(job[k] == root[k] for k in ("toolchain", "binary", "affinity")), "identity")
        sequence = order(case, trial)
        require(list(job["runs"]) == sequence, "launch order")
        results = {tag: measure(case, trial, tag, part) for tag, part in job["runs"].items()}
        if case == "s16":
            expected, _, result["serial"] = results["serial"]
            continue
        require(job["serial"] == root["job"], "wrong parent")
        require(all(r[0] == expected for r in results.values()), "different serial trace")
        pair = compare(case, results, order=sequence)
        result.setdefault(case, {"pairs": []})["pairs"].append(pair)
    for case in LAYOUTS:
        group = result[case]
        pairs = group["pairs"]
        for pair in pairs:
            for tag in ("shared", "incident"):
                obj = pair[tag]
                require(obj["swept"] == 16*3*16**3, "face inventory")
                for k in ("retained", "swept", "received_bytes", "path_checks", "halo_bytes"):
                    require(obj[k] == pairs[0][tag][k], "inconsistent ownership or payload")
            for k in ("support_faces", "vertices", "planes", "polygon_rates"):
                require(pair["incident"][k] == pairs[0]["incident"][k], "different supports")
        for tag in ("shared", "incident"):
            group[tag] = {k: median(p[tag][k] for p in pairs)
                          for k in ("advance", "wall_s", "peak_kib", "received_bytes")}
        group["busiest"] = max(pairs[0]["incident"]["polygon_rates"])
        group["improved"] = sum(p["shared"]["advance"] > p["incident"]["advance"] for p in pairs)
        group["workers"] = CASES[case][2]
    return result


def main():
    source, out = map(Path, sys.argv[1:])
    for name in ("incident_scale.py", "compact_run.py", "dyadic.py"):
        require(sha(Path(__file__).with_name(name)) == sha(source/name), "different runner")
    runs = collect(source)
    result = summarize(runs, sha(source/"incident_scale.py"), sha(source/"scale.sha256"))
    out.mkdir()
    raw = json.dumps(runs, allow_nan=False, separators=(",", ":")).encode()
    (out/"runs.json.gz").write_bytes(gzip.compress(raw, mtime=0))
    (out/"summary.json").write_text(json.dumps(result, allow_nan=False, indent=2)+"\n")
    for path in sorted(out.iterdir()):
        print(sha(path), path.name)


if __name__ == "__main__":
    main()
