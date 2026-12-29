#!/usr/bin/env python3
"""Compare the accounting-only repeat of the worst original energy case."""
import json
import re

from audit import ROOT, check_continuation, check_mpi, sha
from check import LINEAR, PILOTS, growth, limits, read, require


def measurement(root):
    line = (root / "controls/history.txt").read_text()
    m = re.search(r"HISTORY naive=(\S+) corrected=(\S+) budget=(\S+)", line)
    require(m, "uniform cooling test missing")
    old, new, budget = (abs(float(x)) for x in m.groups())
    require(old > 1e-9 and new < 1e-11 and budget < 1e-11, "uniform heat history changed")
    print(f"Uniform cooling error {old:.4g} before and {new:.4g} after compensation.")
    print(f"Corrected uniform budget residual {budget:.4g}.")


def compare(original, revised):
    require(len(original) == len(revised), "missing samples")
    excluded = {"mass", "px", "py", "pz", "total", "cooled"}
    for a, b in zip(original, revised):
        require(a.keys() == b.keys() and all(a[k] == b[k] for k in a if k not in excluded),
                "physical evolution changed")
    require(limits(revised), "revised conservation, field or positivity check failed")
    return max(abs(r["total"]) for r in original), max(abs(r["total"]) for r in revised)


def replay(root):
    old, new = root / "v4", root / "heat"
    metadata = json.loads((new / "manifest.json").read_text())
    previous = json.loads((old / "manifest.json").read_text())["records"]
    records = metadata["records"]
    require(metadata["driver_revision"] == metadata["gate_revision"]
            and metadata["driver_revision"].startswith("0bd1ac94"), "wrong accounting build")
    names = {"controls/" + k + ".txt" for k in ("cooling", "history", "moving", "oblique", "pressure", "rollback")}
    names.update(f"linear/{c}{n}.txt" for c, n in LINEAR)
    names.update(["pilots/m16s29.txt", "extensions/m16s29.txt"])
    require(set(records) == names, "incomplete heat comparison")
    binaries = {}
    for key, r in records.items():
        control = key.startswith("controls/")
        binary = r["solver_sha256"]
        require(r["status"] == 0 and sha(new / key) == r["rows_sha256"]
                and re.fullmatch("[0-9a-f]{64}", binary) and binary == binaries.setdefault(control, binary),
                "changed execution or build")
        if control:
            require("test result: ok. 1 passed; 0 failed" in (new / key).read_text(), "failed control")
    require(sha(new / "mpi.txt") == metadata["mpi_sha256"], "changed MPI log")
    check_mpi((new / "mpi.txt").read_text())
    check_continuation(records["pilots/m16s29.txt"], records["extensions/m16s29.txt"])
    measurement(new)
    print()
    print("| Interval | Samples | Old peak residual | New peak residual | Endpoint cells |")
    print("| --- | ---: | ---: | ---: | --- |")
    endpoints = None
    for part, t0, t1 in [("pilots", 0, 10), ("extensions", 10, 60)]:
        key = part + "/m16s29.txt"
        record = records[key]
        require(record["v4_checkpoint_sha256"] == previous[key]["checkpoint_sha256"]
                and re.fullmatch("[0-9a-f]{64}", record["cells_sha256"])
                and record["cells_sha256"] == record["v4_cells_sha256"], "changed endpoint cells")
        a, b = [read(folder / key, "turbulent", 16, 29, t0, t1)[0] for folder in (old, new)]
        if endpoints:
            require(endpoints == (a[0], b[0]), "different restart samples")
        endpoints = a[-1], b[-1]
        before, after = compare(a, b)
        if t0 == 10:
            require(before > 1e-9, "original failed case missing")
        print(f"| {t0}–{t1} | {len(a)} | {before:.4g} | {after:.4g} | identical |")
    print()
    require(growth(new / "linear"), "accounting build failed linear controls")


def integrated(root):
    """Compare every sample and both checkpoints for the full integrated build."""
    original, corrected = root / "v4", root / "reference"
    old, new = [json.loads((folder / "manifest.json").read_text())["records"]
                for folder in (original, corrected)]
    print()
    print("| Run | Samples | Old peak residual | New peak residual | Matched cell arrays |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for case, n, seed in PILOTS:
        key = ("m" if case == "turbulent" else "h") + f"{n}s{seed}"
        peaks = []
        last, total = None, 0
        for part, t0, t1 in [("pilots", 0, 10), ("extensions", 10, 60)]:
            file = part + "/" + key + ".txt"
            a, b = [read(folder / file, case, n, seed, t0, t1)[0] for folder in (original, corrected)]
            if last:
                require(last == (a[0], b[0]), "mismatched restart sample")
            total += len(a) - int(last is not None)
            last = a[-1], b[-1]
            record = new[file]
            require(record["v4_checkpoint_sha256"] == old[file]["checkpoint_sha256"]
                    and re.fullmatch("[0-9a-f]{64}", record["cells_sha256"])
                    and record["cells_sha256"] == record["v4_cells_sha256"], "changed cell record")
            peaks.append(compare(a, b))
        before, after = map(max, zip(*peaks))
        require(total == 241 and (before >= 1e-9) == (n == 16), "original budget verdict changed")
        print(f"| {key} | {total} | {before:.4g} | {after:.4g} | 2 / 2 |")


if __name__ == "__main__":
    replay(ROOT)
    integrated(ROOT)
