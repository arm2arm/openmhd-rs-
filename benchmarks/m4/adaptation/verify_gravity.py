"""Audit the gas and particle budgets separately from discontinuous PM energies."""
import gzip
import json
from pathlib import Path
import re
import sys
import numpy as np
from verify import DT, FIELD, HERE, maximum, require, review, same_report

MODES = ("mixed", "resume", "equal", "fixed", "off")


def reduce_run(mode, raw):
    lines = iter(raw.decode("ascii").splitlines())
    records = []

    def frame(label, cells, tick):
        name, *data = next(lines).split()
        a = np.array(data, float)
        require(name == label and a.size == 19 and np.isfinite(a).all(), "frame schema")
        require(a[0] == tick*DT and a[1] == cells and a[2] == 64 and
                a[3] > 0 and a[8] == 4 and a[15] > 0, "time, count, mass, pressure")
        require(maximum(a[16:19]-FIELD) <= 1e-9, "mean field")
        records.append(a)
        return a

    start = frame("START", 64, 0)
    require(start[12] == 0, "initial particles at rest")
    prev = start
    jumps, hashes, works, residuals = [], [], [], []
    exchanges = 0
    for i in range(4):
        count = 64 if mode == "fixed" else 65-i%2
        a = frame("EDIT", count, i)
        residuals.append(maximum(a[3:13]-prev[3:13]))
        jumps.append((a[13:15]-prev[13:15]).tolist())
        tag, *items = next(lines).split()
        calls, mixed, gcl, projection, hydro, dark, residual = np.array(items, float)
        require(tag == "KDK" and calls == 2 and np.isfinite(np.array(items, float)).all(),
                "gravity stages")
        require((mixed > 0) == (mode != "equal") and 0 <= gcl <= 1e-12
                and 0 <= projection <= 1e-9 and 0 <= residual <= 1e-10, "gravity clocks")
        exchanges += int(mixed)
        b = frame("END", count, i+1)
        works.append([float(hydro), float(dark)])
        residuals.extend([abs(b[7]-a[7]-hydro), abs(b[12]-a[12]-dark), residual])
        line = next(lines)
        require(re.fullmatch(r"HASH \[(?:[0-9a-f]{2}, ){31}[0-9a-f]{2}\]", line), "digest")
        hashes.append(line[6:-1].replace(", ", ""))
        prev = b
    require(not list(lines) and len(set(hashes)) == 4, "incomplete trajectory")
    states = np.array(records)
    combined = states[:, 4:7]+states[:, 9:12]
    residuals.extend([maximum(states[:, [3, 8]]-start[[3, 8]]), maximum(combined-combined[0]),
                      maximum(prev[[7, 12]]-start[[7, 12]]-np.sum(works, axis=0))])
    require(max(residuals) <= 1e-10, "mass, total momentum and energy minus applied work")
    if mode == "off":
        require(prev[12] == 0 and maximum(works) == 0, "unexpected gravity")
    else:
        require(prev[12] > 0 and maximum(np.array(works)[:, 0]) > 0, "no gravity signal")
    if mode == "fixed":
        require(maximum(jumps) == 0, "spurious edit")
    return dict(budget=float(max(residuals)), cross_bin_faces=exchanges, checkpoints=hashes,
                minimum_pressure=float(states[:, 15].min()), work=works, pm_jumps=jumps,
                max_deposited_jump=maximum(np.array(jumps)[:, 0]),
                max_pair_jump=maximum(np.array(jumps)[:, 1]),
                dark_final_kinetic=float(prev[12]),
                pair_plus_gas_and_kinetic_change=float((prev-start)[[7, 12, 14]].sum())), states


def compare(raw, retained=False):
    reports, states = {}, {}
    for mode in MODES:
        reports[mode], states[mode] = reduce_run(mode, raw[mode])
    require(raw["mixed"] == raw["resume"], "combined restart")
    equal = maximum((states["mixed"]-states["equal"])[:, :15])
    require(equal <= 1e-9, "matched gravity and gas clocks")
    result = dict(cases=reports, same_restart=True, equal_clock_max=equal)
    if retained:
        for report in reports.values():
            require(maximum(report["pm_jumps"]) <= 1e-12, "PM discontinuity")
        standard, unedited = {}, {}
        for mode in ("mixed", "fixed"):
            standard[mode], unedited[mode] = reduce_run(mode, raw[mode+"-rest"])
        deviation = maximum(states["fixed"]-unedited["fixed"])
        require(deviation <= 1e-12, "changed no-edit physics")
        result.update(centroid_reference=standard, unchanged_catalog_max=deviation)
    return result


def extract(root, dest):
    release = review.release(root, "../adaptation/run_case.py")
    require(root.name == dest.name and release["source"].startswith(root.name), "release identity")
    traces, runs = {}, {}
    retained = (root/"bin-mixed-4-retained").is_dir()
    keys = MODES+("mixed-rest", "fixed-rest") if retained else MODES
    for key in keys:
        mode = key.split("-")[0]
        chart = "retained" if retained and key in MODES else "rest"
        job = dict(release, mode=mode, n=4, chart=chart, threads=4)
        raw, uid, seconds = review.raw_case(root, job, mode+"-4-"+chart, [mode, "4", chart, "4"])
        runs[key] = dict(workflow=uid, sha256=review.sha(raw), seconds=seconds)
        traces[key] = raw
    require(len({r["workflow"] for r in runs.values()}) == len(keys), "separate workflows")
    report = dict(release=release, runs=runs, measurements=compare(traces, retained))
    dest.mkdir(exist_ok=True, parents=True)
    for mode in keys:
        (dest/(mode+".gz")).write_bytes(gzip.compress(traces[mode], mtime=0))
    (dest/"gravity.json").write_text(json.dumps(report, indent=2, allow_nan=False)+"\n")


def replay(dest):
    report = review.read(dest/"gravity.json")
    require(report["release"]["script"] == review.digest(HERE/"run_case.py")
            and report["release"]["source"].startswith(dest.name), "release")
    keys = tuple(report["runs"])
    retained = "centroid_reference" in report["measurements"]
    require(keys == (MODES+("mixed-rest", "fixed-rest") if retained else MODES)
            and len({v["workflow"] for v in report["runs"].values()}) == len(keys), "PM suite")
    traces = {mode:gzip.decompress((dest/(mode+".gz")).read_bytes()) for mode in keys}
    require(all(review.sha(raw) == report["runs"][mode]["sha256"] for mode, raw in traces.items()),
            "trace digests")
    require(same_report(compare(traces, retained), report["measurements"]), "report mismatch")
    print("Verified", len(keys), "joint PM traces")
    return traces


def compare_builds(first, second):
    def physical(dest):
        # Check each complete trace and within-build restart before
        # excluding just the executable-bound checkpoint hash lines.
        return {key: b"".join(row for row in trace.splitlines(keepends=True)
                              if not row.startswith(b"HASH "))
                for key, trace in replay(dest).items()}

    a, b = physical(first), physical(second)
    require(a == b, "physical trace changed between builds")
    print("Matched", len(a), "physical traces across builds")


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "--compare":
        compare_builds(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        if len(sys.argv) == 3:
            extract(Path(sys.argv[1]), Path(sys.argv[2]))
        elif len(sys.argv) != 2:
            raise SystemExit("usage: verify_gravity.py [REANA_RESULTS] EVIDENCE or --compare FIRST SECOND")
        replay(Path(sys.argv[-1]))
