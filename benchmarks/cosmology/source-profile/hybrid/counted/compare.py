"""Audit measured and counted TreePM profiles against the same physical records."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from compare_teams import (RECORDS, clock, files, measure, payloads, profile,
                           require, snapshots, verify_receipt)

SOURCE = "3755ec024"
CASES = (("ct1", "profile2"), ("ct2", "profile2"),
         ("ct1", "profile4"), ("ct2", "profile4"), ("rt1", "profile4"),
         ("ct1", "resume3"), ("ct2", "resume3"), ("mt1", "profile4"))


def controls():
    runs = json.loads((HERE / "controls.json").read_bytes())
    tests = ["balance_scope_is_rank_thread_local", "balance_scope_restores_on_unwind",
             "levels_follow_the_dyadic_clocks", "short_walks_keep_the_boundaries",
             "pace_is_relative_and_bounded"]
    require(len(runs) == len(tests) and len({r["inputs"]["solver"] for r in runs.values()}) == 1,
            "control set")
    for i, t in enumerate(tests):
        group = "s" if not i else "b"
        tag = f"ct303755ec02{group}-c{i}"
        name = "domain::evolve::tests::" + t
        cmd = ["timeout", "420", "./solver", "--exact", name, "--nocapture"]
        text = verify_receipt(runs[tag], SOURCE, "om26-" + tag + ".1", cmd, 2 if not i else 1, "3Gi")
        require("test " + name + " ... " in text and "test result: ok. 1 passed; 0 failed" in text, tag)


def report():
    controls()
    baseline = measure.report()
    parent = json.loads((RECORDS / "runs.json").read_bytes())
    runs = json.loads((HERE / "runs.json").read_bytes())
    require(len(runs) == len(CASES) and len({r["inputs"]["solver"] for r in runs.values()}) == 1,
            "comparison groups")
    reference = {}
    failed = []
    summary = {}
    for tag, key in CASES:
        case = tag + key
        entry = runs[case]
        n, t = int(key[-1]), int(tag[-1])
        counted = tag != "mt1"
        policy = "Counted" if counted else "Measured"
        data = files(key, entry, folder=HERE / tag, source=SOURCE,
                     group="ht303755ec02" + tag, threads=t, counted=counted)
        expected = files(key, parent[key])
        require(entry["inputs"]["mpi.tar"] == parent[key]["inputs"]["mpi.tar"], case + " MPI")
        text = entry["progress"]
        for label, value in [("TEAM", t), ("BALANCE", policy)]:
            found = re.findall(rf"^MPI_{label} (\d+) (\w+)$", text, re.MULTILINE)
            require(sorted(found) == [(str(i), str(value)) for i in range(n)], case + label)
        require(snapshots(data) == snapshots(expected), case + " checkpoint and source files")
        steps = [2] if key == "resume3" else [1, 2]
        require(clock(entry, steps) == clock(parent[key], steps), case + " gravity clock")
        metrics = profile(key, text, all_phases=True)
        old = profile(key, parent[key]["progress"], all_phases=True)
        require(set(metrics["phases"]) == set(old["phases"]), case + " parent phase coverage")
        phases = {name: {k: row[k] for k in ("sent_bytes", "reduction_input_bytes")}
                  for name, row in metrics["phases"].items()}
        if counted:
            base = reference.setdefault(key, phases)
            require(set(base) == set(phases), case + " phase coverage")
            for phase, values in phases.items():
                for field, value in values.items():
                    if value != base[phase][field]:
                        failed.append(dict(case=case, phase=phase, field=field,
                                           expected=base[phase][field], observed=value))
        summary[case] = dict(threads=t, ranks=n, balance=policy, phases=phases,
                             physical_files_identical=True, **payloads(metrics))
    return dict(cases=summary, tests=5, material_sha256=baseline["material_sha256"],
                passed=not failed, failed_limits=failed)


if __name__ == "__main__":
    result = report()
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    if not result["passed"]:
        sys.exit("Counted traffic varied. See failed_limits in the report.")
