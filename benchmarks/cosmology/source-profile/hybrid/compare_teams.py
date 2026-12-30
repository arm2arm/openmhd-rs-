"""Replay rank and thread comparisons using the same profile and physical readers."""
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import measure
from measure import RECORDS, audit, case, clock, files, profile, require, verify_receipt

LAYOUTS = (("profile1", 1), ("profile1", 2), ("profile1", 4), ("profile2", 2),
           ("profile4", 1), ("profile4", 2), ("resume3", 2))


def controls():
    runs = json.loads((HERE / "controls.json").read_bytes())
    seen = set()
    for k, r in runs.items():
        name = r["args"][-2]
        require(name not in seen and k.startswith("hy30a83602cf"), "test identity")
        seen.add(name)
        cpus = 4 if name.startswith("threads::") else 1
        args = ["timeout", "420", "./solver", "--exact", name, "--nocapture"]
        text = verify_receipt(r, "a83602cff", "om26-" + k + ".1", args, cpus, "3Gi")
        require("test " + name + " ... " in text and "test result: ok. 1 passed; 0 failed" in text, k)
    require(len(seen) == 30 and sum(t.startswith("threads::") for t in seen) == 2, "control set")


def snapshots(data):
    return {k: v for k, v in data.items() if k != "history.tsv"}


def payloads(metrics):
    phases = metrics["phases"]
    total = phases["source step"]["sent_bytes"]
    refresh = phases["mass refresh"]["sent_bytes"]
    require(total >= refresh, "inclusive payload")
    return dict(source_bytes=total, refresh_bytes=refresh, other_source_bytes=total - refresh)


def repeats(parent, threaded):
    folder = HERE / "repeats"
    runs = json.loads((folder / "runs.json").read_bytes())
    key = "profile4"
    require(len(runs) == 4, "four repeats")
    records = {}
    for name, prefix, entry in (("p", "2e17f6fb4", parent), ("h", "a83602cff", threaded)):
        base = files(key, parent) if name == "p" else files(
            key, entry, folder=HERE / "t1", source=prefix, group="ht30a83602cft1")
        rows = [payloads(profile(key, entry["progress"]))]
        for suffix in ("a", "b"):
            tag = f"r{name}{suffix}t1"
            r = runs[tag + key]
            data = files(key, r, folder=folder / tag, source=prefix, group="ht30" + tag)
            require(r["inputs"] == entry["inputs"], tag + " binary and inputs")
            require(snapshots(data) == snapshots(base), tag + " physical files")
            require(clock(r, [1, 2]) == clock(entry, [1, 2]), tag + " gravity clock")
            rows.append(payloads(profile(key, r["progress"])))
        records[prefix] = dict(trials=rows,
                               repeatable=len({v["source_bytes"] for v in rows}) == 1,
                               outside_refresh_fixed=len({v["other_source_bytes"] for v in rows}) == 1)
    return records


def report():
    controls()
    baseline = measure.report()
    parent = json.loads((RECORDS / "runs.json").read_bytes())
    runs = json.loads((HERE / "runs.json").read_bytes())
    require(len(runs) == len(LAYOUTS) and len({r["inputs"]["solver"] for r in runs.values()}) == 1,
            "workflow set")
    summary = {}
    failed = []
    for key, t in LAYOUTS:
        slug = f"t{t}{key}"
        entry = runs[slug]
        n = int(key[-1])
        request = files(key, entry, folder=HERE / f"t{t}", source="a83602cff",
                        group=f"ht30a83602cft{t}", threads=t)
        expected = files(key, parent[key])
        require(entry["inputs"]["mpi.tar"] == parent[key]["inputs"]["mpi.tar"], "MPI package")
        teams = re.findall(r"^MPI_TEAM (\d+) (\d+)$", entry["progress"], re.MULTILINE)
        require(sorted((int(r), int(s)) for r, s in teams) == [(i, t) for i in range(n)], slug + " team")
        require(snapshots(request) == snapshots(expected), slug + " physical files")
        state, *_ = audit(request, n, 4096, 1.e-12, 0.01, 0.010101, sink=True, dense=True,
                          particle_eta=float(case.ETA))
        require(state["hashes"] == baseline["material_sha256"], slug + " fields")
        steps = [2] if key == "resume3" else [1, 2]
        require(clock(entry, steps) == clock(parent[key], steps), slug + " gravity clock")
        metrics = profile(key, entry["progress"])
        for label in ("source cells", "source step", "route births", "sink transfer"):
            for count in ("sent_bytes", "reduction_input_bytes"):
                actual = metrics["phases"][label][count]
                expected_value = baseline["cases"][key]["phases"][label][count]
                if actual != expected_value:
                    failed.append(dict(case=slug, phase=label, field=count,
                                       expected=expected_value, observed=actual))
        summary[slug] = dict(ranks=n, threads=t, peak_bytes=metrics["peak_bytes"],
                             unavailable=metrics["unavailable"], elapsed_ns=metrics["phases"]["all"]["max_ns"],
                             source_cells_ns=metrics["phases"]["source cells"]["max_ns"],
                             source_step_ns=metrics["phases"]["source step"]["max_ns"],
                             physical_files_identical=True,
                             parent=payloads(baseline["cases"][key]), observed=payloads(metrics))
    reruns = repeats(parent["profile4"], runs["t1profile4"])
    return dict(cases=summary, tests=30, material_sha256=baseline["material_sha256"],
                repeated_four_rank_runs=reruns, passed=not failed, failed_limits=failed)


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    if not result["passed"]:
        sys.exit("Source traffic varied. See failed_limits in the report.")
