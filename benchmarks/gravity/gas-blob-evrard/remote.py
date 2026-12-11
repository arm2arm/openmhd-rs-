"""REANA build and bounded case entry points."""
import gzip
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import platform
import subprocess
import sys
import threading
import time


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    return digest(path.read_bytes())


def save(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


PREFIX_TAGS = {b"team", b"parameters", b"budget", b"frame", b"cell", b"topology"}


def verify_live_prefix(exe, case, env, stdout, stderr, status):
    """Keep the long child at its pilot boundary until its output is verified."""
    data = Path("pilot-prefix.txt").read_bytes()
    if digest(data) != case["pilot_prefix_sha256"]:
        raise ValueError("Wrong pilot prefix digest")
    expected = iter(data.splitlines(keepends=True))
    with subprocess.Popen([exe, case["case"]], env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=stderr) as child:
        def copy():
            pending = next(expected, None)
            try:
                for line in child.stdout:
                    stdout.write(line)
                    if pending is None or line.split(b" ", 1)[0] not in PREFIX_TAGS:
                        continue
                    if line != pending:
                        status["prefix_error"] = "Cold restart differs from the accepted pilot records"
                        child.kill()
                        return
                    pending = next(expected, None)
                    if pending is None:
                        stdout.flush()
                        child.stdin.write(b"verified-pilot-prefix\n")
                        child.stdin.flush()
                        status["pilot_prefix_verified"] = True
            except Exception as error:
                status["prefix_error"] = str(error)
                child.kill()

        reader = threading.Thread(target=copy)
        reader.start()
        try:
            rc = child.wait(timeout=case["timeout_seconds"])
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            rc = 124
        finally:
            reader.join()
        return rc if rc or status["pilot_prefix_verified"] else 1


def build(jobs=2):
    from remote import OUTPUT, SOURCE, WORK, environment, verify_source

    snapshot_path = WORK / "snapshot.json"
    snapshot = json.loads(snapshot_path.read_text())
    verify_source(snapshot)
    packet = SOURCE / "benchmarks/gravity/gas-blob-evrard"
    receipt = dict(source_revision=snapshot["source_revision"],
                   snapshot_sha256=sha(snapshot_path), runtime_sha256=sha(OUTPUT / "runtime.json"),
                   registration_sha256=sha(packet / "registration.json"), sites_sha256=sha(packet / "sites.txt"),
                   commands=[])
    env = dict(environment(), CARGO_BUILD_JOBS=str(jobs), CARGO_NET_RETRY="5", CARGO_HTTP_TIMEOUT="90",
               RAYON_NUM_THREADS="2")

    def run(output, argv):
        output_path = OUTPUT / output
        with output_path.open("wb") as stream:
            rc = subprocess.run(argv, cwd=SOURCE, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
        receipt["commands"].append(dict(command=list(map(str, argv)), returncode=rc,
                                        output=output, sha256=sha(output_path)))
        save(OUTPUT / "build.json", receipt)
        if rc:
            print(output_path.read_text()[-8000:], flush=True)
            raise SystemExit(rc)

    run("fmt.log", ["cargo", "fmt", "--check"])
    args = ["--locked", "-p", "cosmology", "--example", "gas-blob-evrard"]
    run("compile.log", ["cargo", "build", "--release", *args])
    run("clippy.log", ["cargo", "clippy", *args, "--", "-D", "warnings"])
    binary = OUTPUT / "gas-blob-evrard"
    subprocess.run(["strip", "-o", binary, SOURCE / "target/release/examples/gas-blob-evrard"], check=True)
    packed = binary.with_suffix(".gz")
    packed.write_bytes(gzip.compress(binary.read_bytes(), compresslevel=6, mtime=0))
    receipt.update(binary_sha256=sha(binary), gzip_sha256=sha(packed))
    run("initial.txt", [binary, "initial"])
    run("initial.json", [sys.executable, packet / "check.py", OUTPUT / "initial.txt"])
    verify_source(snapshot)


def run():
    case = json.loads(Path("case.json").read_text())
    packed = b"".join(Path(part).read_bytes() for part in case["parts"])
    binary = gzip.decompress(packed)
    if (digest(packed) != case["gzip_sha256"] or digest(binary) != case["binary_sha256"]
            or not binary.startswith(b"\x7fELF")):
        raise ValueError("Incorrect executable checksums or format")
    exe = Path("program").absolute()
    exe.write_bytes(binary)
    exe.chmod(0o755)
    out = Path("outputs")
    out.mkdir()
    env = dict(os.environ, RAYON_NUM_THREADS=str(case["threads"]), OMP_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1")
    start = datetime.now(timezone.utc).isoformat()
    timer = time.monotonic()
    save(out / "start.json", dict(started_utc=start, case=case["case"],
                                 source_revision=case["source_revision"]))
    prefix_status = {}
    with (out / "stdout.txt").open("xb") as stdout, (out / "stderr.txt").open("xb") as stderr:
        if case["case"] == "long-indexed-six-hour":
            prefix_status["pilot_prefix_verified"] = False
            rc = verify_live_prefix(exe, case, env, stdout, stderr, prefix_status)
        else:
            try:
                rc = subprocess.run([exe, case["case"]], env=env, stdout=stdout, stderr=stderr,
                                    timeout=case["timeout_seconds"]).returncode
            except subprocess.TimeoutExpired:
                rc = 124
    record = dict(case, command=["./program", case["case"]], returncode=rc,
                  elapsed_seconds=time.monotonic()-timer, started_utc=start,
                  ended_utc=datetime.now(timezone.utc).isoformat(), platform=platform.platform(),
                  runner_sha256=sha(Path(__file__)),
                  stdout_sha256=sha(out / "stdout.txt"), stderr_sha256=sha(out / "stderr.txt"))
    record.update(prefix_status)
    for name in ("cpu.max", "memory.max"):
        path = Path("/sys/fs/cgroup") / name
        if path.exists():
            record[name] = path.read_text().strip()
    save(out / "run.json", record)
    print((out / "stderr.txt").read_text()[-20000:], flush=True)
    raise SystemExit(rc)


def checks(source_gate=False):
    from remote import OUTPUT, SOURCE, WORK, environment, verify_source

    snapshot = json.loads((WORK / "snapshot.json").read_text())
    verify_source(snapshot)
    env = dict(environment(), CARGO_BUILD_JOBS="4", RUST_TEST_THREADS="4")
    receipt = dict(source_revision=snapshot["source_revision"], commands=[])
    tasks = {
        "workspace-clippy.log": ["cargo", "clippy", "--all-targets", "--all-features", "--locked"],
        "workspace-tests.log": ["cargo", "test", "--workspace", "--locked"],
    }
    if source_gate:
        tasks = {"source-test.log": ["cargo", "test", "--locked", "-p", "mhd-vector-pot", "--lib",
                                    "moving3::tests::unmagnetized_event_source_preserves_heat_and_uncertified_motion_guard",
                                    "--", "--exact"]}
    for name, args in tasks.items():
        path = OUTPUT / name
        start = time.monotonic()
        with path.open("wb") as stream:
            try:
                rc = subprocess.run(args, cwd=SOURCE, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                    timeout=600 if source_gate else 3600).returncode
            except subprocess.TimeoutExpired:
                rc = 124
        receipt["commands"].append(dict(command=args, output=name, returncode=rc,
                                        elapsed_seconds=time.monotonic()-start, sha256=sha(path)))
        save(OUTPUT / "workspace-checks.json", receipt)
    verify_source(snapshot)
    raise SystemExit(int(any(c["returncode"] for c in receipt["commands"])))


if __name__ == "__main__":
    {"build": build, "profile-build": lambda: build(jobs=4), "six-hour-build": lambda: build(jobs=4),
     "run": run, "checks": checks,
     "source-test": lambda: checks(source_gate=True)}[sys.argv[1]]()
