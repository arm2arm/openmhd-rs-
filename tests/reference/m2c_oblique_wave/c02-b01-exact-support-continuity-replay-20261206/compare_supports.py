"""Measure exact continuation proposals on six already accepted B01 intervals."""
from collections import Counter
import os
from pathlib import Path
import statistics
import subprocess
import sys

from recovery_support import checked_members, pin, read, require, write


def trial(stage, archived, mode, label):
    import review_evolution
    import review_metric_event_window
    from jitter_geometry import PeriodicCover
    from replay import replay
    from support_continuity import ContinuityCover

    require(mode in ("edge", "continued"), "one of the two reviewer modes")
    previous = {}
    counts = Counter()

    def cover(*args, **kwargs):
        kwargs["dual_proposal"] = False
        if mode == "continued":
            return ContinuityCover(*args, previous=previous, **kwargs)
        return PeriodicCover(*args, **kwargs)

    original_cells = review_evolution.cells

    def observe_cells(periodic, workers):
        nonlocal previous
        current = {}
        for cell, volume, faces in original_cells(periodic, workers):
            owner = cell["id"]
            require(owner not in current, "one support set per owner")
            method = cell.pop("surface_method")
            current[owner] = cell.pop("previous_cell_supports")
            counts[method] += 1
            yield cell, volume, faces
        require(current.keys() == periodic.points.keys(), "complete previous-cell inventory")
        previous = current

    review_metric_event_window.PeriodicCover = cover
    if mode == "continued":
        review_evolution.cells = observe_cells
    replay(stage, archived, 4, label)
    summary = read(stage / f"{label}.json")
    if mode == "edge":
        counts["cold"] = summary["output"]["cells"]
    else:
        require(counts["continued"] > 0 and counts["cold"] == 8**3,
                "every later cell had an earlier support set and some passed certification")
    require(sum(counts.values()) == summary["output"]["cells"], "counted every checked geometry")
    write(stage / f"{label}-supports.json", dict(method=mode, **counts))


def main(stage, archived):
    checked_members(stage, "stage.sha256")
    selected = read(stage / "selection.json")
    reservation = read(stage / "dispatch.json")
    require(os.environ["SLURM_JOB_ID"] == reservation["job"]
            and len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 4,
            "the matched four-core comparison")
    cores = set()
    for cpu in os.sched_getaffinity(0):
        topology = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology")
        cores.add(tuple((topology / name).read_text().strip() for name in ("physical_package_id","core_id")))
    require(len(cores) == 4, "one logical CPU per physical core")

    original = archived / "runs/879"
    require(pin(archived / "inputs.sha256") == selected["inputs"]
            and pin(original / "outputs.sha256") == selected["outputs"], "the original B01 input and output inventories")
    subprocess.run(["sha256sum","--quiet","--strict","-c","inputs.sha256"], cwd=archived, check=True)
    subprocess.run(["sha256sum","--quiet","--strict","-c","-"], cwd=original, input=(
                   selected["native_stdout_sha256"] + "  stdout.raw\n").encode(), check=True)

    repetitions = []
    for index, mode in enumerate(("edge","continued","continued","edge"), 1):
        label = f"run{index:02}"
        subprocess.run([sys.executable, "-B", str(stage / "compare_supports.py"),
                        str(stage), str(archived), mode, label], cwd=stage, check=True)
        repetition = read(stage / f"{label}.json")
        activity = read(stage / f"{label}-supports.json")
        repetitions.append((repetition, activity))
        print(mode, repetition["seconds"], activity, flush=True)
    require(all(row["passed"] and row["output"] == repetitions[0][0]["output"] for row, _ in repetitions),
            "identical selected cell, face, harmonic and flux results")
    baselines = read(stage / "earlier-reference.json")
    retained = repetitions[0][0]["output"]
    require(all(retained[key] == baselines[key] for key in ("prefix","cells","geometry_sha256","harmonic_sha256")),
            "same exact geometry and native prefix as the previous frozen reviewer")
    medians = {mode: statistics.median(row["seconds"] for row, activity in repetitions
                                      if activity["method"] == mode) for mode in ("edge","continued")}
    write(stage / "verification.json", dict(
        schema="m2c-b01-exact-support-continuity-replay-v1", job=reservation["job"], selection=selected,
        original_prefix_matched=True, independent_outputs_identical=True, workers=4,
        median_seconds=medians, fractional_reduction=1-medians["continued"]/medians["edge"],
        activity=[activity for _, activity in repetitions],
        result_pins={str(i):pin(stage / f"run{i:02}.json") for i in range(1,5)},
        native_executed=False,
    ))


if __name__ == "__main__":
    stage, archived = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
    if len(sys.argv) == 5:
        trial(stage, archived, sys.argv[3], sys.argv[4])
    else:
        main(stage, archived)
