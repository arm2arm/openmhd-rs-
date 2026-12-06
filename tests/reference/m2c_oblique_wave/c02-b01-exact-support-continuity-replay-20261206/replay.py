"""Replay the same strict B01 prefix at two review worker counts."""

import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import time

from recovery_support import checked_members, pin, read, require, write


def cpu_seconds():
    return sum(value.ru_utime + value.ru_stime for value in (resource.getrusage(resource.RUSAGE_SELF),
                                                              resource.getrusage(resource.RUSAGE_CHILDREN)))


def replay(stage, old_case, workers, tag):
    import review_checkpoint_window as review
    from review_evolution import RawLines, SnapshotMeasurement

    original = old_case / "runs" / "879"
    inputs = old_case / "inputs"
    native = read(original / "result.json")
    retained = read(original / "review.json")
    verified = read(original / "verified.json")
    plan = read(stage / "selection.json")
    parent = (inputs / "parent.bin").read_bytes()
    prior = read(inputs / "parent-review.json")
    require(pin(original / "verified.json") == plan["verified"]
            and verified["workflow"] == "slurm/879" and verified["passed"]
            and retained["case"] == native["case"] == read(inputs / "case.json")
            and pin(original / "checkpoint.bin") == verified["checkpoint"]
            and pin(original / "review.json") == verified["review"]
            and pin(original / "result.json") == verified["native"]
            and pin(inputs / "review-plan.json") == verified["plan"],
            "same retained independently reviewed strict case")
    require(workers in (4, 8), "one registered worker layout")
    cpus = sorted(os.sched_getaffinity(0))[:workers]
    require(len(cpus) == workers, "sufficient affinity for the selected workers")
    os.sched_setaffinity(0, set(cpus))

    widths = []
    geometry = hashlib.sha256()
    ledgers = []
    harmonic = hashlib.sha256()
    reviewed_cells = 0

    class CompletedPrefix(Exception):
        pass

    original_cell = SnapshotMeasurement.add_cell
    def cell_record(self, cell, *args, **kwargs):
        nonlocal reviewed_cells
        reviewed_cells += 1
        harmonic.update(json.dumps([self.step, cell["id"], cell["harmonic_bounds"]],
                                   separators=(",", ":"), allow_nan=False).encode() + b"\n")
        return original_cell(self, cell, *args, **kwargs)
    SnapshotMeasurement.add_cell = cell_record

    original_snapshot = review.measure_snapshot
    def snapshot(*args, **kwargs):
        result = original_snapshot(*args, **kwargs)
        widths.append(result[0]["time"])
        geometry.update(json.dumps([result[0], sorted(result[1].items())],
                                    sort_keys=True, allow_nan=False).encode() + b"\n")
        if len(widths) == 1:
            require(result[0] == retained["initial"], "same archived initial independent diagnostics")
        return result
    review.measure_snapshot = snapshot

    original_ledger = review.verify_ledger
    def ledger(*args, **kwargs):
        result = original_ledger(*args, **kwargs)
        index = len(ledgers)
        serialized = json.loads(json.dumps(result, allow_nan=False))
        require(serialized == retained["ledgers"][index]["ledger"], "same archived per-face physical ledger")
        ledgers.append(serialized)
        if len(ledgers) == plan["intervals"]:
            raise CompletedPrefix
        return result
    review.verify_ledger = ledger

    started = time.monotonic()
    cpu_start = cpu_seconds()
    with (original / "stdout.raw").open("rb") as stream:
        raw = RawLines(stream)
        try:
            review.measure(raw, native, (inputs / "catalog.txt").read_bytes(),
                           (original / "checkpoint.bin").read_bytes(), workers, parent, prior,
                           capture_boost_endpoints=True)
        except CompletedPrefix:
            pass
        else:
            raise ValueError("the reviewer did not stop at the registered prefix")
    elapsed = time.monotonic() - started
    cpu = cpu_seconds() - cpu_start
    require(len(ledgers) == plan["intervals"] and len(widths) == plan["intervals"] + 1
            and reviewed_cells == 512 * len(widths), "complete six-interval review prefix")
    evaluated = dict(prefix=dict(bytes=raw.size, sha256=raw.hash.hexdigest()), times=widths, ledgers=ledgers,
                     geometry_sha256=geometry.hexdigest(), harmonic_sha256=harmonic.hexdigest(), cells=reviewed_cells)
    write(stage / f"{tag}.json", dict(workers=workers, cpus=cpus, seconds=elapsed,
                                     cpu_seconds=cpu, output=evaluated, passed=True))


def main():
    stage, old_case = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
    if len(sys.argv) > 3:
        replay(stage, old_case, int(sys.argv[3]), sys.argv[4])
        return
    checked_members(stage, "stage.sha256")
    selected = read(stage / "selection.json")
    reservation = read(stage / "dispatch.json")
    require(os.environ["SLURM_JOB_ID"] == reservation["job"]
            and os.environ["SLURMD_NODENAME"] == "nnew002"
            and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 8,
            "original eight-core matched validation allocation")
    cpus = os.sched_getaffinity(0)
    cores = set()
    for cpu in cpus:
        topology = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        cores.add(tuple((topology / name).read_text().strip() for name in ("physical_package_id","core_id")))
    require(len(cores) == 8, "one logical CPU per physical core")
    original = old_case / "runs/879"
    inputs = old_case / "inputs"
    require(pin(old_case / "inputs.sha256") == selected["inputs"]
            and pin(original / "outputs.sha256") == selected["outputs"], "same archived input and output manifests")
    subprocess.run(["sha256sum","--quiet","--strict","-c","inputs.sha256"], cwd=old_case, check=True)
    subprocess.run(["sha256sum","--quiet","--strict","-c","-"], cwd=original, input=(
                   selected["native_stdout_sha256"] + "  stdout.raw\n").encode(), check=True)
    for name in ("case.json", "review-plan.json", "parent.bin", "parent-review.json"):
        require((inputs / name).is_file(), "same independently reviewed inputs")
    results = []
    for index, n in enumerate((4, 8, 8, 4), 1):
        tag = f"run{index:02}"
        subprocess.run([sys.executable, "-B", str(stage / "replay.py"), str(stage), str(old_case), str(n), tag],
                       cwd=stage, check=True)
        results.append(read(stage / f"{tag}.json"))
    require(all(row["passed"] and row["output"] == results[0]["output"] for row in results),
            "identical selected cell, face, harmonic and flux results")
    medians = {n: statistics.median(row["seconds"] for row in results if row["workers"] == n) for n in (4,8)}
    reduction = 1 - medians[8] / medians[4]
    write(stage / "verification.json", dict(job=reservation["job"], selection=selected, matched_archived_outputs=True,
                                           median_seconds=medians, fractional_reduction=reduction,
                                           eligible_for_eight_worker_continuation=reduction >= 0.25,
                                           result_pins={str(i):pin(stage / f"run{i:02}.json") for i in range(1,5)},
                                           native_executed=False))
    print("B01 review seconds", medians, "relative reduction", reduction, flush=True)


if __name__ == "__main__":
    main()
