"""REANA build and preflight for the frozen gas blob benchmark."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

from remote import OUTPUT, SOURCE, WORK, environment, sha, verify_source


snapshot = json.loads((WORK / "snapshot.json").read_text())
verify_source(snapshot)
env = dict(environment(), CARGO_BUILD_JOBS="2", CARGO_NET_RETRY="5", CARGO_HTTP_TIMEOUT="90")
common = ["--locked", "--release", "-p", "cosmology", "--example", "gas-blob"]
data = {"source_revision": snapshot["source_revision"],
        "snapshot_sha256": sha(WORK / "snapshot.json"),
        "runtime_sha256": sha(OUTPUT / "runtime.json"),
        "registration_sha256": sha(SOURCE / "benchmarks/gravity/gas-blob/registration.json"),
        "commands": [], "programs": {}}


def save():
    (OUTPUT / "build.json").write_text(json.dumps(data, indent=2) + "\n")


def run(name, command, input_path=None):
    log = OUTPUT / name
    with log.open("wb") as stream:
        payload = input_path.read_bytes() if input_path else None
        rc = subprocess.run(command, cwd=SOURCE, env=env, input=payload,
                            stdout=stream, stderr=subprocess.STDOUT).returncode
    data["commands"].append({"command": command, "returncode": rc, "log_sha256": sha(log)})
    save()
    if rc:
        print(log.read_text()[-8000:])
        raise SystemExit(rc)
    return log


def artifact(name, built):
    stripped = OUTPUT / name
    subprocess.run(["strip", "-o", stripped, built], check=True)
    packed = OUTPUT / (name + ".gz")
    packed.write_bytes(gzip.compress(stripped.read_bytes(), compresslevel=6, mtime=0))
    data["programs"][name] = {"sha256": sha(stripped), "gzip_sha256": sha(packed)}
    return stripped


run("build.log", ["cargo", "build", *common])
records = run("compile-kick.log",
              ["cargo", "test", *common, "--no-run", "--message-format=json"])
messages = (json.loads(line) for line in records.read_text().splitlines() if line.startswith("{"))
kicks = [Path(m["executable"]) for m in messages if m.get("reason") == "compiler-artifact"
         and m.get("executable") and m["target"]["name"] == "gas-blob" and m["profile"]["test"]]
if len(kicks) != 1:
    raise SystemExit("Expected one gas kick test executable")
example = artifact("gas-blob", SOURCE / "target/release/examples/gas-blob")
test = artifact("gas-blob-kick", kicks[0])
registration = run("parameters.txt", [str(example), "--registration"])
run("registration.log", [sys.executable, "benchmarks/gravity/gas-blob/check.py"], registration)
listing = run("kick-list.txt", [str(test), "--list", "--format", "terse"])
if listing.read_text().strip() != "tests::gas_kick_is_atomic_and_preserves_thermal_state: test":
    raise SystemExit("Expected exactly the registered gas kick test")
verify_source(snapshot)
save()
print((OUTPUT / "registration.log").read_text(), flush=True)
