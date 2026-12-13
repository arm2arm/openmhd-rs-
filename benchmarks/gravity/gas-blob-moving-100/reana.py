#!/usr/bin/env python3
"""Stage a pinned build and fan out independent short REANA cases."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_reana as freezer
from reana_cases import IMAGE, sha

NAME = HERE.name
FIXED = HERE.parent / "gas-blob/evidence/20261211/run.py"
CASES = ("gravity", "control", "fixed-kick")
REPLAYS = ("half-hlld-gravity", "half-hlld-control", "half-pressure-gravity", "half-pressure-control")
BUILD_LOGS = ("compile.log", "preflight.txt", "preflight.json", "compile-fixed-kick.log")


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def step(name, command, cpus, memory):
    return dict(name=name, environment=IMAGE, compute_backend="kubernetes",
                kubernetes_cpu_request=str(cpus), kubernetes_cpu_limit=str(cpus),
                kubernetes_memory_limit=memory, commands=[command])


def workflow(directory, inputs, outputs, steps):
    path = directory / "reana.yaml"
    write(path, dict(version="0.9.0", inputs={"files": inputs},
                     workflow=dict(type="serial", specification={"steps": steps}),
                     outputs={"files": ["outputs/" + item for item in outputs]}))
    return path


def prepare(directory, contact=False, one_tff=False):
    accepted = freezer.allowed
    root_files = {"Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "reana/remote.py"}
    prefixes = ("crates/", "apps/", str(HERE.relative_to(ROOT)) + "/")
    freezer.allowed = lambda p: accepted(p) and (
        p in root_files or (p.startswith(prefixes) and "/evidence/" not in p)
    )
    freezer.prepare(directory, minimal=True, compact_history=True)
    path = directory / "snapshot.json"
    snapshot = json.loads(path.read_text())
    if snapshot["dirty_status"]:
        raise ValueError("Commit a clean source revision before freezing the REANA inputs")
    shutil.copyfile(HERE / "build.py", directory / "build.py")
    snapshot["upload_sha256"]["build.py"] = sha(directory / "build.py")
    logs = BUILD_LOGS[:-1] if contact else BUILD_LOGS
    programs = [NAME + ".gz"] if contact else [NAME + ".gz", "fixed-kick.gz"]
    build_command = "python3 build.py" + (" --unmagnetized-hlld" if contact else "")
    if one_tff:
        build_command += " --one-free-fall-time"
    spec = workflow(directory, ["snapshot.json", *sorted(snapshot["upload_sha256"])],
                    ["build.json", "runtime.json", *logs, *programs],
                    [step("prepare-pinned-rust", "python3 remote.py prepare", 2, "4Gi"),
                     step("build-and-preflight", build_command, 2, "4Gi")])
    snapshot["workflow_sha256"] = sha(spec)
    write(path, snapshot)


def fanout(build_dir, contact=False, one_tff=False):
    outputs = build_dir / "outputs"
    snapshot_path = build_dir / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text())
    receipt_path = outputs / "build.json"
    receipt = json.loads(receipt_path.read_text())
    runtime_path = outputs / "runtime.json"
    runtime = json.loads(runtime_path.read_text())
    registration = HERE / "registration.json"
    comparator = sha(HERE / "hlld-registration.json") if contact else None
    horizon = sha(HERE / "one-tff-registration.json") if one_tff else None
    logs = BUILD_LOGS[:-1] if contact else BUILD_LOGS
    if (receipt["source_revision"] != snapshot["source_revision"]
            or receipt["snapshot_sha256"] != sha(snapshot_path)
            or receipt["runtime_sha256"] != sha(runtime_path)
            or receipt["registration_sha256"] != sha(registration)
            or receipt.get("comparator_registration_sha256") != comparator
            or receipt.get("one_tff_registration_sha256") != horizon
            or runtime["image"] != IMAGE or runtime["machine"] != "x86_64"
            or runtime["snapshot_sha256"] != receipt["snapshot_sha256"]
            or "1.85.1" not in runtime["rustc"]
            or [cmd["log"] for cmd in receipt["commands"]] != list(logs)
            or any(cmd["returncode"] or cmd["log_sha256"] != sha(outputs / cmd["log"])
                   for cmd in receipt["commands"])
            or not json.loads((outputs / "preflight.json").read_text())["passed"]):
        raise ValueError("A matching successful build and preflight are required")
    subprocess.run([sys.executable, HERE / "check.py", "--preflight", outputs / "preflight.txt"],
                   check=True, stdout=subprocess.DEVNULL)
    if contact:
        preflight = (outputs / "preflight.txt").read_text().splitlines()
        if not {"metric unmagnetized_hlld 1", "metric contact_preflight 1"} <= set(preflight):
            raise ValueError("Missing selected HLLD contact and stage evidence")
    leaves = {}
    cases = CASES[:2] if contact else CASES
    if one_tff:
        cases = (*cases, *REPLAYS)
    for case in cases:
        program = "fixed-kick" if case == "fixed-kick" else NAME
        hashes = receipt["programs"][program]
        artifact = outputs / (program + ".gz")
        packed = artifact.read_bytes()
        binary = gzip.decompress(packed)
        if (sha(artifact) != hashes["gzip_sha256"] or not binary.startswith(b"\x7fELF")
                or hashlib.sha256(binary).hexdigest() != hashes["sha256"]):
            raise ValueError(f"{program}: wrong executable format or digest")
        dest = build_dir.parent / case
        dest.mkdir()
        shutil.copyfile(FIXED, dest / "run.py")
        parts = []
        chunk = 1024 * 1024
        for start in range(0, len(packed), chunk):
            part = f"program.part{len(parts):03d}"
            (dest / part).write_bytes(packed[start:start + chunk])
            parts.append(part)
        args = ["--ignored", "--exact", "tests::gas_kick_is_atomic_and_preserves_thermal_state"
                ] if case == "fixed-kick" else [case.split("-")[-1]]
        record = dict(case=case, source_revision=receipt["source_revision"],
                      build_sha256=sha(receipt_path), registration_sha256=sha(registration),
                      binary_sha256=hashes["sha256"], gzip_sha256=hashes["gzip_sha256"],
                      arguments=args, parts=parts)
        if contact and not case.startswith("half-pressure-"):
            args.insert(0, "--unmagnetized-hlld")
            record["comparator_registration_sha256"] = comparator
        if one_tff and case in CASES[:2]:
            args.insert(1, "--one-free-fall-time")
            record["one_tff_registration_sha256"] = horizon
        write(dest / "case.json", record)
        workflow(dest, ["run.py", "case.json", *parts], ["run.json", "stdout.txt", "stderr.txt"],
                 [step("run-" + case, "python3 run.py", 1, "2Gi")])
        leaves[case] = dest
    return leaves


def client(command, directory, *args):
    return subprocess.run([*command, *args], cwd=directory, capture_output=True, text=True, timeout=300)


def submit(command, directory, name):
    result = client(command, directory, "run", "-w", name)
    (directory / "submission.log").write_text(result.stdout + result.stderr)
    print(result.stdout.strip(), flush=True)
    if result.returncode:
        # A dropped client connection can occur after server creation. Inspect
        # the same name before any retry using the REANA recovery procedure.
        print(f"Submission status uncertain for {name}; checking server status.", flush=True)


def collect(command, directory, name):
    prior = None
    for _ in range(180):
        status = client(command, directory, "status", "-w", name, "--json")
        if not status.returncode:
            row, = json.loads(status.stdout)
            current = (row["status"], row.get("progress"))
            if current != prior:
                print(name, *current, flush=True)
                prior = current
            if current[0] in ("finished", "failed", "stopped"):
                write(directory / "status.json", row)
                logs = client(command, directory, "logs", "-w", name)
                (directory / "reana.log").write_text(logs.stdout + logs.stderr)
                files = json.loads((directory / "reana.yaml").read_text())["outputs"]["files"]
                if current[0] != "finished":
                    listing = client(command, directory, "ls", "-w", name, "outputs/*", "--json")
                    available = {item["name"] for item in json.loads(listing.stdout)} if not listing.returncode else set()
                    files = [file for file in files if file in available]
                if not files:
                    return False
                result = client(command, directory, "download", "-w", name, *files)
                if result.returncode:
                    print(result.stdout, result.stderr, flush=True)
                return (current[0] == "finished" and not result.returncode
                        and all((directory / file).is_file() for file in files))
        time.sleep(10)
    raise RuntimeError(f"No terminal status after 30 minutes: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="fresh local output directory")
    parser.add_argument("stem", help="unique REANA workflow name prefix")
    parser.add_argument("--client", default="reana-client")
    parser.add_argument("--unmagnetized-hlld", action="store_true")
    parser.add_argument("--one-free-fall-time", action="store_true")
    parser.add_argument("--resume-build", action="store_true",
                        help="collect a submitted build before any case packets have been staged")
    args = parser.parse_args()
    if args.one_free_fall_time and not args.unmagnetized_hlld:
        parser.error("--one-free-fall-time requires --unmagnetized-hlld")
    command = shlex.split(args.client)
    build = args.directory.absolute() / "build"
    name = args.stem + "-build"
    if args.resume_build:
        if not (build / "submission.log").is_file() or any((build.parent / case).exists() for case in (*CASES, *REPLAYS)):
            parser.error("--resume-build requires a submitted build and no local case packets")
    else:
        prepare(build, args.unmagnetized_hlld, args.one_free_fall_time)
        submit(command, build, name)
    if not collect(command, build, name + ".1"):
        return 1
    leaves = fanout(build, args.unmagnetized_hlld, args.one_free_fall_time)

    def case_worker(item):
        case, directory = item
        name = args.stem + "-" + case
        submit(command, directory, name)
        return collect(command, directory, name + ".1")

    with ThreadPoolExecutor(max_workers=len(leaves)) as pool:
        return 0 if all(list(pool.map(case_worker, leaves.items()))) else 1


if __name__ == "__main__":
    raise SystemExit(main())
