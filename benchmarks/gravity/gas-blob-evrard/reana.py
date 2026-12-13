#!/usr/bin/env python3
"""Stage and collect the immutable build, then individually gated REANA runs."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
spec = importlib.util.spec_from_file_location(
    "gas_blob_reana", HERE.parent / "gas-blob-moving-100/reana.py")
common = importlib.util.module_from_spec(spec)
spec.loader.exec_module(common)
from reana_cases import sha
from check import evaluate
from remote import PREFIX_TAGS

REG = json.loads((HERE / "registration.json").read_text())
BUILD_LOGS = ("fmt.log", "compile.log", "clippy.log", "initial.txt", "initial.json")
PROGRAM = "gas-blob-evrard.gz"
SIX_HOUR = "six-hour.json"
SIX_PILOT = "pilot-indexed-six-hour"
SIX_LONG = "long-indexed-six-hour"
SEVEN_HOUR = "seven-hour.json"
SEVEN_LONG = "long-indexed-seven-hour"


def execution():
    plan = json.loads((HERE / SIX_HOUR).read_text())
    if plan["registration_sha256"] != sha(HERE / "registration.json"):
        raise ValueError("The six-hour plan does not match the scientific registration")
    total = sum(plan[key] for key in ("prepare_job_seconds", "build_job_seconds",
        "pilot_job_seconds", "long_job_seconds", "reserve_seconds"))
    if total != plan["total_job_wall_seconds"] or total != 21600:
        raise ValueError("Incorrect six-hour budget")
    return plan


def extended_execution(previous):
    plan = json.loads((HERE / SEVEN_HOUR).read_text())
    charged = sum(previous[key] for key in ("prepare_job_seconds", "build_job_seconds",
                                           "pilot_job_seconds", "reserve_seconds"))
    wrapper = previous["long_job_seconds"] - previous["long_executor_seconds"]
    if (plan["previous_plan_sha256"] != sha(HERE / SIX_HOUR)
            or plan["previous_decision_sha256"] != sha(HERE / "evidence/20261211/six-hour/decision.json")
            or plan["total_job_wall_seconds"] != 25200
            or charged + plan["long_job_seconds"] != plan["total_job_wall_seconds"]
            or plan["long_job_seconds"] - plan["long_executor_seconds"] != wrapper):
        raise ValueError("Incorrect seven-hour budget or historical receipts")
    return plan


def prefix_records(path, last_frame):
    rows = []
    current = None
    last_cell = f"cell {REG['geometry']['count']-1} ".encode()
    for line in path.read_bytes().splitlines(keepends=True):
        tag = line.split(b" ", 1)[0]
        if tag in PREFIX_TAGS:
            rows.append(line)
        if tag == b"frame":
            current = int(line.split()[1])
        elif current == last_frame and line.startswith(last_cell) and line.endswith(b"\n"):
            return b"".join(rows)
    raise ValueError(f"{path} lacks the complete frame {last_frame}")


def prepare_build(dest, mode):
    freezer = common.freezer
    accepted = freezer.allowed
    root_files = {"Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "reana/remote.py"}
    if mode == "checks":
        root_files.add("docs/galaxy/fixtures/geometry3_analytic_v1.json")
    prefixes = ("crates/", "apps/", str(HERE.relative_to(ROOT)) + "/")
    freezer.allowed = lambda p: accepted(p) and (
        p in root_files or (p.startswith(prefixes) and "/evidence/" not in p)
    )
    freezer.prepare(dest, minimal=True, compact_history=True)
    metadata_path = dest / "snapshot.json"
    metadata = json.loads(metadata_path.read_text())
    if metadata["dirty_status"]:
        raise ValueError("Commit the frozen registration and implementation first")
    shutil.copyfile(HERE / "remote.py", dest / "evrard.py")
    metadata["upload_sha256"]["evrard.py"] = sha(dest / "evrard.py")
    outputs = {
        "checks": ["workspace-checks.json", "workspace-clippy.log", "workspace-tests.log"],
        "source-test": ["workspace-checks.json", "source-test.log"],
        "build": ["build.json", PROGRAM, *BUILD_LOGS],
        "profile-build": ["build.json", PROGRAM, *BUILD_LOGS],
        "six-hour-build": ["build.json", PROGRAM, *BUILD_LOGS],
    }[mode]
    job = common.step(mode, "python3 evrard.py " + mode, 2 if mode == "build" else 4,
                      "4Gi" if mode == "build" else "8Gi")
    prep = common.step("prepare", "python3 remote.py prepare", 2, "4Gi")
    if mode == "six-hour-build":
        plan = execution()
        prep["kubernetes_job_timeout"] = plan["prepare_job_seconds"]
        job["kubernetes_job_timeout"] = plan["build_job_seconds"]
    config = common.workflow(dest, ["snapshot.json", *sorted(metadata["upload_sha256"])],
        ["runtime.json", *outputs], [prep, job])
    metadata["workflow_sha256"] = sha(config)
    common.write(metadata_path, metadata)


def prepare_case(dest, case, resources=None, site_job_limit=None):
    extended = case == SEVEN_LONG
    case = SIX_LONG if extended else case
    build = dest.parent / "build"
    out = build / "outputs"
    executable = out / PROGRAM
    receipt = json.loads((out / "build.json").read_text())
    snapshot = json.loads((build / "snapshot.json").read_text())
    if (receipt["snapshot_sha256"] != sha(build / "snapshot.json")
            or receipt["source_revision"] != snapshot["source_revision"]
            or receipt["registration_sha256"] != sha(HERE / "registration.json")
            or receipt["sites_sha256"] != sha(HERE / "sites.txt")
            or receipt["runtime_sha256"] != sha(out / "runtime.json")
            or receipt["gzip_sha256"] != sha(executable)
            or [c["output"] for c in receipt["commands"]] != list(BUILD_LOGS)
            or any(c["returncode"] or sha(out / c["output"]) != c["sha256"]
                   for c in receipt["commands"])
            or not json.loads((out / "initial.json").read_text())["passed"]):
        raise ValueError("REANA build and initial geometry need a verified pass")
    if case == "long":
        pilot = dest.parent / "pilot"
        verdict = json.loads((pilot / "verdict.json").read_text())
        run_path = pilot / "outputs/run.json"
        run = json.loads(run_path.read_text())
        elapsed = run["elapsed_seconds"]
        projection = elapsed * REG["stepping"]["long_frames"] / REG["stepping"]["pilot_frames"]
        if (not verdict["passed"] or verdict["stdout_sha256"] != sha(pilot / "outputs/stdout.txt")
                or run["returncode"] != 0 or run["binary_sha256"] != receipt["binary_sha256"]
                or run.get("resource_profile_sha256") != (sha(resources) if resources else None)
                or projection > REG["execution"]["long_runtime_projection_limit_seconds"]):
            raise ValueError(f"Pilot verdict or long runtime prerequisite failed (linear estimate {projection:.1f} s)")
    cpus = REG["execution"]["compute_cpus"]
    memory = REG["execution"]["compute_memory"]
    if resources:
        profile = json.loads(resources.read_text())
        if profile["registration_sha256"] != receipt["registration_sha256"]:
            raise ValueError("Resource profile belongs to a different numerical registration")
        cpus, memory = profile["compute_cpus"], profile["compute_memory"]
    profile_case = case in {"profile-baseline", "profile-indexed"}
    extra = {}
    extra_files = []
    deadline = None
    pilot_prefix = None
    if profile_case:
        calibration = json.loads((HERE / "event-profile.json").read_text())
        if (calibration["registration_sha256"] != receipt["registration_sha256"]
                or cpus != calibration["compute_cpus"] or memory != calibration["compute_memory"]):
            raise ValueError("The timed replay must use the frozen event-profile configuration")
        timeout = calibration["timeout_seconds"]
    elif case in {SIX_PILOT, SIX_LONG}:
        plan = execution()
        budget = extended_execution(plan) if extended else plan
        build_spec = json.loads((build / "reana.yaml").read_text())
        steps = build_spec["workflow"]["specification"]["steps"]
        if (steps[-1]["name"] != "six-hour-build"
                or steps[0]["kubernetes_job_timeout"] != plan["prepare_job_seconds"]
                or steps[-1]["kubernetes_job_timeout"] != plan["build_job_seconds"]
                or (cpus, memory) != (plan["compute_cpus"], plan["compute_memory"])):
            raise ValueError("The six-hour cases require their shared pinned build and resource profile")
        extra["execution_plan_sha256"] = sha(HERE / (SEVEN_HOUR if extended else SIX_HOUR))
        if case == SIX_PILOT:
            deadline = plan["pilot_job_seconds"]
            timeout = plan["pilot_executor_seconds"]
        else:
            if site_job_limit is None or site_job_limit <= 0:
                raise ValueError("Supply the confirmed site per-job limit before preparing the long case")
            pilot_dir = dest.parent / SIX_PILOT / "outputs"
            pilot_stdout = pilot_dir / "stdout.txt"
            pilot_receipt = pilot_dir / "run.json"
            run = json.loads(pilot_receipt.read_text())
            verdict = evaluate(pilot_stdout)
            archive = HERE / plan["indexed_replay"]
            elapsed = run["elapsed_seconds"]
            if (not verdict["passed"] or verdict["case"] != SIX_PILOT
                    or run["case"] != SIX_PILOT or run["returncode"] != 0
                    or run["stdout_sha256"] != verdict["stdout_sha256"]
                    or run["binary_sha256"] != receipt["binary_sha256"]
                    or run["build_sha256"] != sha(out / "build.json")
                    or run["resource_profile_sha256"] != sha(resources)
                    or run["execution_plan_sha256"] != sha(HERE / SIX_HOUR)
                    or not math.isfinite(elapsed) or not 0 < elapsed <= plan["pilot_executor_seconds"]
                    or sha(archive) != plan["indexed_replay_sha256"]
                    or prefix_records(pilot_stdout, plan["indexed_replay_frame"])
                       != prefix_records(archive, plan["indexed_replay_frame"])):
                raise ValueError("The original pilot gates and indexed replay prefix must pass")
            if extended and (budget["pilot_run_sha256"] != sha(pilot_receipt)
                    or budget["build_sha256"] != sha(out / "build.json")
                    or run["runner_sha256"] != sha(HERE / "remote.py")):
                raise ValueError("The extended run requires the archived build, pilot and runner")
            deadline = min(site_job_limit, budget["long_job_seconds"])
            timeout = budget["long_executor_seconds"] - (budget["long_job_seconds"] - deadline)
            forecast = plan["projection_with_headroom_multiplier"] * elapsed
            if forecast > timeout:
                raise ValueError(f"Measured pilot projects {forecast:.1f} s with headroom; {timeout} s is available")
            pilot_prefix = prefix_records(pilot_stdout, plan["pilot_frame"])
            extra.update(pilot_run_sha256=sha(pilot_receipt),
                         pilot_elapsed_seconds=elapsed, projected_elapsed_seconds=forecast)
        extra["kubernetes_job_timeout"] = deadline
    else:
        timeout = REG["execution"][case+"_timeout_seconds"]
    dest.mkdir()
    shutil.copyfile(HERE / "remote.py", dest / "evrard.py")
    data = executable.read_bytes()
    parts = []
    for offset in range(0, len(data), 1024**2):
        part = f"program.part{len(parts):03d}"
        (dest / part).write_bytes(data[offset:offset+1024**2])
        parts.append(part)
    if pilot_prefix is not None:
        path = dest / "pilot-prefix.txt"
        path.write_bytes(pilot_prefix)
        extra["pilot_prefix_sha256"] = sha(path)
        extra_files.append(path.name)
    common.write(dest / "case.json", dict(
        case=case, parts=parts, source_revision=receipt["source_revision"],
        registration_sha256=receipt["registration_sha256"],
        build_sha256=sha(out / "build.json"), binary_sha256=receipt["binary_sha256"],
        gzip_sha256=receipt["gzip_sha256"], timeout_seconds=timeout,
        threads=cpus, resource_profile_sha256=sha(resources) if resources else None,
        event_profile_sha256=sha(HERE / "event-profile.json") if profile_case else None,
        **extra,
    ))
    step = common.step(SEVEN_LONG if extended else case, "python3 evrard.py run", cpus, memory)
    if deadline is not None:
        step["kubernetes_job_timeout"] = deadline
    common.workflow(dest, ["case.json", "evrard.py", *parts, *extra_files],
        ["start.json", "run.json", "stdout.txt", "stderr.txt"],
        [step])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("stem")
    build_modes = {"build", "profile-build", "six-hour-build", "checks", "source-test"}
    cases = build_modes | {"pilot", "long", "profile-baseline", "profile-indexed", SIX_PILOT, SIX_LONG, SEVEN_LONG}
    parser.add_argument("case", choices=sorted(cases))
    parser.add_argument("--collect-only", action="store_true")
    parser.add_argument("--submit-only", action="store_true",
                        help="submit the workflow and return to a separate monitor")
    parser.add_argument("--site-job-limit", type=int,
                        help="confirmed maximum Kubernetes pod deadline for a budgeted long case")
    parser.add_argument("--resources", type=Path, help="frozen resource-only profile for a case")
    args = parser.parse_args()
    if "REANA_SERVER_URL" not in os.environ and "REANA_ACCESS_TOKEN" not in os.environ:
        path = Path.home() / ".config/openmhd/reana-p4n.json"
        private = json.loads(path.read_text())
        os.environ.update(REANA_SERVER_URL=private["server_url"],
                          REANA_ACCESS_TOKEN=private["access_token"])
    dest = args.directory.absolute() / ("build" if args.case in {"profile-build", "six-hour-build"} else args.case)
    name = f"{args.stem}-{args.case}"
    command = ["reana-client"]
    if not args.collect_only:
        if args.case in build_modes:
            prepare_build(dest, args.case)
        else:
            prepare_case(dest, args.case, args.resources, args.site_job_limit)
        common.submit(command, dest, name)
        if args.submit_only:
            return 0
    workflow_name = name + ".1"
    # The common collector watches for 30 minutes at a time. A workspace
    # check has up to an hour for tests after preparation and Clippy.
    windows = {SIX_LONG: 12, SEVEN_LONG: 14, "checks": 3, "long": 3, SIX_PILOT: 3}.get(args.case, 1)
    for window in range(windows):
        try:
            return 0 if common.collect(command, dest, workflow_name) else 1
        except RuntimeError as error:
            if (window == windows - 1
                    or str(error) != f"No terminal status after 30 minutes: {workflow_name}"):
                raise
            print(f"Continuing to collect {workflow_name}.", flush=True)


if __name__ == "__main__":
    raise SystemExit(main())
