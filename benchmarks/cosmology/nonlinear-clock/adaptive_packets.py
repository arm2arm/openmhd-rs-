"""Verify workflow metadata and replay the clocks and particle inventories in ADAPTIVE.md."""

import argparse
from hashlib import sha256
import json
from pathlib import Path

from adaptive_run import CASES, EARLY, EPOCHS, INITIAL, SOLVER, SOURCE, arguments, audit, digest, require
from late_packets import unpack


HERE = Path(__file__).resolve().parent
STORE = HERE.parents[2] / "tests/reference/c1_nonlinear_clock/adaptive-1d7e6b3b46"
CHECKS = {
    "AdaptiveRun": ("bin_ledger", "registered_matrix", "particle_inventory", "selections_are_distinct"),
    "AdaptiveComparison": ("missing_inventories", "reference_and_signed_power",
                            "mesh_halo_is_diagnostic", "case_and_digest_binding"),
}


def pins(cls):
    files = [HERE/"adaptive_run.py", HERE/"test_adaptive_run.py"] if cls == "AdaptiveRun" else [
        HERE/"adaptive_comparison.py", HERE/"test_adaptive_comparison.py",
        HERE.parent/"matched_box_metrics.py"]
    return {f.name: digest(f) for f in files}


def launches(early):
    """Bind the intended full jobs to the five verified controls."""
    record = json.loads((STORE/"launch.json").read_bytes())
    first = json.loads((STORE/"early"/"provenance.json").read_bytes())
    jobs = record["launches"]
    require(record["schema"] == "openmhd-c1-matched-adaptive-launch-v1"
            and record["revision"] == first["revision"] and set(jobs) == set(CASES),
            "full launch inventory")
    for key, job in jobs.items():
        prior = first["runs"][key]
        require(job["name"] == f"om26-adpf26-{key}.1" and job["early_workflow"] == early[key][0]
                and job["args"] == prior["args"][:-1]
                and all(job[k] == prior[k] for k in ("cpu", "threads", "memory", "inputs", "image_sha256")),
                f"{key}: full launch differs from high-redshift control")
    return jobs


def receipts(early):
    expected = None if early else launches(receipts(True))
    folder = STORE / ("early" if early else "full")
    manifest = json.loads((folder/"provenance.json").read_bytes())
    require(manifest["revision"] == "1d7e6b3b4644b535b36dd5622f53b03e8a318333"
            and manifest["binaries"]["cosmology-box"] == SOLVER, "wrong solver build")
    tests = {key: cls for cls, methods in CHECKS.items() for key in methods} if early else {}
    require(set(manifest["runs"]) == set(CASES) | set(tests), "incomplete workflow inventory")
    found, seen = {}, set()
    for name, run in manifest["runs"].items():
        body = (folder/(name+".txt")).read_bytes()
        require(run["name"] not in seen and run["return_code"] == 0
                and run["trailing_lfs_removed"] in (0, 1, 2)
                and sha256(body).hexdigest() == run["archived_sha256"]
                and sha256(body + b"\n"*run["trailing_lfs_removed"]).hexdigest()
                == run["output_sha256"], f"{name}: damaged or duplicate receipt")
        seen.add(run["name"])
        if name in tests:
            cls = tests[name]
            method = cls + ".test_" + name
            script = "test_adaptive_run.py" if cls == "AdaptiveRun" else "test_adaptive_comparison.py"
            require(run["args"] == ["python3", "-B", script, method, "-v"]
                    and run["inputs"] == pins(cls) and run["cpu"] == run["threads"] == 1
                    and run["memory"] == "1Gi" and method in body.decode()
                    and b"Ran 1 test in " in body and body.rstrip().endswith(b"\nOK"),
                    f"{name}: invalid control")
            continue
        if expected is not None:
            require(all(run[k] == expected[name][k] for k in (
                "name", "args", "threads", "cpu", "memory", "inputs", "command_sha256", "image_sha256")),
                f"{name}: wrong full workflow")
        row = json.loads(body)
        args = ["python3", "-B", "adaptive_run.py", name] + (["--early"] if early else [])
        files = {"configuration.txt", "snapshots.csv", "block_timesteps.csv",
                 *(f"particles-{i:04}.csv" for i in range(2 if early else 4))}
        require(run["args"] == args and run["cpu"] == run["threads"] == 8
                and run["memory"] == "20Gi" and run["inputs"] == {
                    "solver": SOLVER, "initial.csv": SOURCE, "adaptive_run.py": digest(HERE/"adaptive_run.py")}
                and row["case"] == name and row["early"] is early
                and row["command"] == arguments(name) and row["binary"] == SOLVER
                and row["initial"] == SOURCE and set(row["files"]) == files
                and row["files"]["particles-0000.csv"] == INITIAL
                and row["epochs"] == [1/64, *(EARLY if early else EPOCHS)],
                f"{name}: wrong solver invocation or outputs")
        found[name] = (run["name"], row)
    return found


def replay(folder, key, early, row):
    """Check all staged files. Refuse an altered clock or stale computed summary."""
    expected = json.loads((folder/"receipt.json").read_bytes())
    require(expected == row and all(digest(folder/f) == h for f, h in row["files"].items()),
            f"{key}: staged files changed")
    measured = json.loads(json.dumps(audit(folder, key, early)))
    require(all(row[k] == v for k, v in measured.items()), f"{key}: trajectory audit changed")
    return measured


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--full", action="store_true", help="use full histories instead of the early controls")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--unpack", nargs=2, type=Path, metavar=("PACKETS", "OUTPUT"))
    mode.add_argument("--replay", type=Path, metavar="OUTPUT")
    args = cli.parse_args()
    rows = receipts(not args.full)
    if not args.full:
        launches(rows)
    for key, (workflow, record) in rows.items():
        dest = args.replay
        if args.unpack:
            source, dest = args.unpack
            unpack(source/key/"trajectory.tar.gz", dest/key, record)
        if dest:
            print(key, json.dumps(replay(dest/key, key, not args.full, record), sort_keys=True))
        else:
            print(key, workflow)
