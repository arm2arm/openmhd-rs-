"""Verify the frozen window build and prepare the standing cases without evolving them."""

import gzip
import os
import shutil
import subprocess
import sys
from pathlib import Path

from checkpoint_pair_data import file_pin
from evolution_inputs import RESOLVED_FACE_CHECKPOINT_MODE, RESOLVED_LIMITERS_CHECKPOINT_MODE, require
from slurm_b01_window import read, write


root, build, first_step = map(Path, sys.argv[1:4])
solver_source, expected_binary = sys.argv[4:6]
require((build/"controls-a02-complete.txt").read_text().strip() == "complete", "completed restored-window controls")
subprocess.run(["sha256sum", "--strict", "-c", "inputs.sha256", "--quiet"], cwd=build, check=True)
control = build/"controls-a02"
subprocess.run(["sha256sum", "--strict", "-c", "controls.sha256", "--quiet"], cwd=control, check=True)
smoke = read(control/"window-control.json")
require(smoke["identical_checkpoint_snapshot"] is True and smoke["rejects_different_boost"] is True
        and smoke["rejects_legacy_profile"] is True and len(smoke["windows"]) == 2,
        "successful native handoff and both negative controls")
binary = build/"target/release/examples/m2c-alfven"
require(file_pin(binary)["sha256"] == expected_binary, "the native binary that passed the restart controls")
first_step_inputs = file_pin(first_step/"inputs.sha256")
require(first_step_inputs["sha256"] == "8e2e11fbfc1935640b771a15f87b493810efafcd1a4a5cc711327666bf4335c7",
        "original scheduled first-step inputs")
first_selection = read(first_step/"selection.json")
require(first_selection["source"] == "78ef5bd2047b8fe2474b3e1319747c24365e0d89",
        "original resolved-limiters first-step build")
body = gzip.compress(binary.read_bytes(), mtime=0)
cases = {}
for boost in range(3):
    label = f"standing-{boost}"
    stage = root/"window1"/"cases"/label
    inputs = stage/"inputs"
    (stage/"runs").mkdir()
    original = read(stage/"original-case.json")
    require(original["args"] == [RESOLVED_FACE_CHECKPOINT_MODE, "standing", "catalog.txt", "4", "128",
                                 "8", str(boost), "checkpoint.bin"]
            and original["catalog_sha256"] == first_selection["catalog_sha256"]
            and original["runner"] == file_pin(inputs/"run.py")["sha256"]
            and (original["threads"], original["seconds"], original["memory"]) == (4, 14220, "16Gi"),
            "registered catalog, boost, native runner and resources")
    case = dict(original, source=solver_source, binary=expected_binary, build="newton-limiters-window-"+solver_source[:10],
                reviewer=solver_source, wrapper=file_pin(inputs/"checkpoint_window_case.py")["sha256"],
                args=[RESOLVED_LIMITERS_CHECKPOINT_MODE, *original["args"][1:]])
    write(inputs/"case.json", case)
    with (inputs/"program.gz").open("xb") as stream:
        stream.write(body)
    plan = dict(schema="m2c-b01-slurm-window-plan-v1", case=file_pin(inputs/"case.json"),
                catalog=file_pin(inputs/"catalog.txt"), program_gzip=file_pin(inputs/"program.gz"),
                workers=8, readers={p.name:file_pin(p) for p in sorted(inputs.glob("*.py"))},
                parent=None, reviewer_source=solver_source)
    write(inputs/"review-plan.json", plan)
    proof = subprocess.check_output(["/usr/bin/python3", "-BS", "slurm_b01_window.py", "--preflight"],
                                    cwd=inputs, env=dict(os.environ, PYTHONPATH=""), text=True)
    with (inputs/"preflight.json").open("x") as stream:
        stream.write(proof)
    preflight = read(inputs/"preflight.json")
    require(preflight["native_executed"] is False and preflight["plan"] == file_pin(inputs/"review-plan.json"),
            "closed first-window input preflight")
    shutil.copyfile(root/"source/slurm_b01_window.sbatch", stage/"window.sbatch")
    with (stage/"inputs.sha256").open("x") as stream:
        for path in sorted([stage/"window.sbatch", *inputs.iterdir()]):
            stream.write(f"{file_pin(path)['sha256']}  {path.relative_to(stage)}\n")
    subprocess.run(["sha256sum", "--strict", "-c", "inputs.sha256", "--quiet"], cwd=stage, check=True)
    cases[label] = file_pin(stage/"inputs.sha256")
write(root/"release.json", dict(source=solver_source, binary=expected_binary,
                               first_step_stage=str(first_step), first_step_inputs=first_step_inputs,
                               first_step_source=first_selection["source"], first_step_binary=first_selection["binary"],
                               catalog_sha256=first_selection["catalog_sha256"], control=file_pin(control/"window-control.json"),
                               cases=cases))
