"""Replay the source arithmetic controls and rank-change evidence without evolving cells."""
import csv
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
RECORDS = HERE / "evidence"
DRIVER = HERE.parents[1] / "source-driver-mpi"
sys.path.insert(0, str(DRIVER))
import case
from audit import audit, compare_tables, require, rows, sha, verify_receipt

STARS = "cosmic::stars::"
TESTS = {
    "signed": (6, STARS + "sum::tests::signed_cancellation_subnormals_and_ties_round_once"),
    "overflow": (3, STARS + "sum::tests::nonfinite_row_is_atomic_and_global_overflow_rejects_all"),
    "boundary": (5, STARS + "stellar_mpi::tests::all_fields_cross_batch_and_owner_boundaries_without_rounding"),
    "prefix": (4, STARS + "stellar_mpi::tests::empty_owners_keep_time_and_share_the_birth_prefix"),
    "host": (5, STARS + "k08::divided::exact_host_mass_rounds_once_under_repartition"),
    "atomic": (2, "rejected_owner_keeps_the_collective_source_step_atomic"),
    "direct": (3, "g3_direct_and_two_three_two_one_owners_match"),
    "hole": (3, "k08_activation_force_and_heat_survive_new_owners"),
    "threaded": (4, "threads::fractional_births_match_across_teams"),
    "bad": (4, "threads::first_bad_cell_and_retried_draws_match_across_teams"),
    "thermal": (1, "ordinary_hot_gas_cools_without_any_stellar_transfers"),
    "g3": (1, "dense_source_matches_physical_g3_and_the_disabled_control"),
}


def verify(entry, rev, key, args, cpu, memory):
    name = f"om26-c3b30{rev[:8]}{key}-test.1"
    require(entry["source"] == rev and len(rev) == 40, "solver revision")
    arch, count, _, ram = entry["resources"]
    # nproc sees OMP_NUM_THREADS=1. The declared CPU count is in verify_receipt().
    requested = int(memory.removesuffix("Gi")) << 30
    require(arch == "x86_64" and int(count) >= 1 and int(ram) == requested, "resources")
    return verify_receipt(entry, rev, name, args, cpu, memory)


def authenticate():
    controls = json.loads((RECORDS / "controls.json").read_bytes())
    rev = controls["revision"]
    require(rev == "6ac404a03d9ecf93333a11f3b77bc3f8bf2ef8f6", "code version")
    require(set(TESTS) == set(controls["runs"]), "control inventory")
    for names in (("signed", "overflow", "boundary", "prefix", "host"),
                  ("atomic", "direct", "hole"), ("threaded", "bad", "thermal", "g3")):
        require(len({controls["runs"][k]["inputs"]["solver"] for k in names}) == 1,
                "changed test binary")
    for key, (cpu, test) in TESTS.items():
        cmd = ["timeout", "240", "./solver", "--exact", test, "--nocapture"]
        text = verify(controls["runs"][key], rev, key, cmd, cpu, "2Gi")
        require("test " + test + " ... " in text and "ok\n\ntest result: ok. 1 passed; 0 failed" in text,
                "control " + key)
    jobs = json.loads((RECORDS / "receipts.json").read_bytes())
    require(set(jobs) == {"direct3", "seed2", "resume3"}, "driver inventory")
    require(len({row["inputs"]["mpi.tar"] for row in jobs.values()}) == 1, "MPI input")
    data = {}
    for key, row in jobs.items():
        n = int(key[-1])
        cmd = ["timeout", "900", "python3", "-B", "case.py", key]
        text = verify(row, rev, key, cmd, n, "4Gi")
        args = case.inputs(key)
        expected = ["./bin/mpiexec", "-launcher", "fork", "-iface", "lo", "-n", str(n),
                    "./solver", *args]
        require("COMMAND " + json.dumps(expected) in text and text.rstrip().endswith("verified " + key),
                "driver invocation")
        require(row["inputs"]["solver"] == controls["solver"]
                and row["inputs"]["case.py"] == sha((DRIVER / "case.py").read_bytes()), "solver or driver")
        pids = re.findall(rf"SOURCE rank=(\d+) size={n} pid=(\d+)", text)
        require(sorted(int(i) for i, _ in pids) == list(range(n)) and
                len({pid for _, pid in pids}) == n, "MPI process identities")
        if key == "resume3":
            previous = sha((RECORDS / "seed2.xz").read_bytes())
            require("INPUT " + previous in text and row["inputs"]["previous.xz"] == previous,
                    "restart chain")
        packed = (RECORDS / (key + ".xz")).read_bytes()
        require(f"OUTPUT {sha(packed)} {len(packed)}" in text, "output archive")
        digests = json.loads(next(s[6:] for s in text.splitlines() if s.startswith("FILES ")))
        require(digests["restart.bin"] == digests["a-" + args[3] + ".bin"], "snapshot")
        data[key] = case.unpack(packed)
        require({p for p in digests if p.endswith(".tsv")} ==
                {p for p in data[key] if p.endswith(".tsv")}, "history inventory")
        require(all(sha(b) == digests[p] for p, b in data[key].items()), "output digests")
    return data


def differences(x, y):
    raw = [list(csv.DictReader(row.decode().splitlines(), delimiter="\t")) for row in (x, y)]
    require(raw[0][0].keys() == raw[1][0].keys(), "changed source columns")
    return [{key: [a[key], b[key]] for key in a if a[key] != b[key]}
            for a, b in zip(*raw, strict=True)]


def baseline(report, tables):
    """Check all three prior outputs against their own receipts and the new physical rows."""
    records = DRIVER / "evidence"
    jobs = json.loads((records / "receipts.json").read_bytes())
    original = {}
    for key in report:
        blob = (records / (key + ".xz")).read_bytes()
        require(f"OUTPUT {sha(blob)} {len(blob)}" in jobs[key]["progress"], "previous archive")
        original[key] = case.unpack(blob)
        summary, _, holes, stars = audit(original[key], int(key[-1]), 4096, 1e-12, 0.01,
                                         float(case.inputs(key)[3]), sink=True, dense=True)
        require(summary["hashes"] == report[key]["hashes"], "changed physical records")
        require([holes, stars] == tables[key][1:], "changed sink or birth records")
    return original["direct3"], original["resume3"]


def replay():
    data = authenticate()
    report, tables = {}, {}
    for key, files in data.items():
        n = int(key[-1])
        summary, *records = audit(files, n, 4096, 1e-12, 0.01, float(case.inputs(key)[3]),
                                  sink=True, dense=True)
        require(summary["steps"] == (1 if key == "seed2" else 2) and
                summary["stars"] == summary["steps"] * 4096, "steps and births")
        for path in ("sources.tsv", "holes.tsv", "restart.bin"):
            summary[path] = sha(files[path])
        summary["header"] = sha(files["restart.bin"][:2048])
        report[key], tables[key] = summary, records
    for path in ("sources.tsv", "holes.tsv"):
        require(data["resume3"][path].startswith(data["seed2"][path]), "prefix bytes")
    for new, old in zip(tables["resume3"], tables["seed2"], strict=True):
        require(new[:len(old)] == old, "prefix history")
    a, b = tables["direct3"], tables["resume3"]
    fresh, resumed = data["direct3"], data["resume3"]
    require(report["direct3"]["hashes"] == report["resume3"]["hashes"], "physical rows")
    require(a[1:] == b[1:], "hole or ordered birth data")
    require(fresh["sources.tsv"] == resumed["sources.tsv"], "source table bytes")
    require(fresh["holes.tsv"] == resumed["holes.tsv"], "sink table bytes")
    require(fresh["restart.bin"] == resumed["restart.bin"], "native checkpoint bytes")
    left, right = baseline(report, tables)
    mismatches = differences(left["sources.tsv"], right["sources.tsv"])
    require(all("cooled" in row and "scaled_thermal" in row for row in mismatches),
            "old cooling discrepancy")
    old_error = compare_tables(rows(left["sources.tsv"]), rows(right["sources.tsv"]))
    require(left["restart.bin"] != right["restart.bin"], "old checkpoint mismatch")
    return dict(cases=report, source_max_relative=compare_tables(a[0], b[0]),
                same_source_bytes=True, same_checkpoint_bytes=True, same_hole_bytes=True,
                same_ordered_birth_records=True,
                unchanged_physical_hashes_and_births_and_holes=True,
                previous_source_max_relative=old_error,
                previous_same_checkpoint_bytes=False, previous_differences=mismatches)


if __name__ == "__main__":
    print(json.dumps(replay(), sort_keys=True, indent=2, allow_nan=False))
