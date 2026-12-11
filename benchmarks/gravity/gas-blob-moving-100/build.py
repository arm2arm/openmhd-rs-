"""Build the pinned Linux executable and gate the initial state before fan-out."""
import gzip
import json
from pathlib import Path
import subprocess
import sys

from remote import OUTPUT, SOURCE, WORK, environment, sha, verify_source


NAME = "gas-blob-moving-100"
PACKET = Path("benchmarks/gravity") / NAME
flags = sys.argv[1:]
contact = "--unmagnetized-hlld" in flags
one_tff = flags == ["--unmagnetized-hlld", "--one-free-fall-time"]
if flags not in ([], ["--unmagnetized-hlld"]) and not one_tff:
    raise SystemExit("Unknown build selection")
snapshot = json.loads((WORK / "snapshot.json").read_text())
verify_source(snapshot)
env = dict(environment(), CARGO_BUILD_JOBS="2", CARGO_NET_RETRY="5", CARGO_HTTP_TIMEOUT="90")
receipt = {
    "source_revision": snapshot["source_revision"],
    "snapshot_sha256": sha(WORK / "snapshot.json"),
    "runtime_sha256": sha(OUTPUT / "runtime.json"),
    "registration_sha256": sha(SOURCE / PACKET / "registration.json"),
    "commands": [],
    "programs": {},
}
if contact:
    registration = SOURCE / PACKET / "hlld-registration.json"
    method = json.loads(registration.read_text())
    if method["baseline_registration_sha256"] != receipt["registration_sha256"]:
        raise SystemExit("The original cloud registration changed")
    receipt["comparator_registration_sha256"] = sha(registration)
if one_tff:
    registration = SOURCE / PACKET / "one-tff-registration.json"
    horizon = json.loads(registration.read_text())
    if (horizon["physical_registration_sha256"] != receipt["registration_sha256"]
            or horizon["hlld_registration_sha256"] != receipt["comparator_registration_sha256"]):
        raise SystemExit("The inherited cloud registrations changed")
    receipt["one_tff_registration_sha256"] = sha(registration)


def save():
    (OUTPUT / "build.json").write_text(json.dumps(receipt, indent=2) + "\n")


def run(log_name, args):
    log = OUTPUT / log_name
    with log.open("wb") as stream:
        rc = subprocess.run(args, cwd=SOURCE, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
    receipt["commands"].append(dict(command=list(map(str, args)), returncode=rc,
                                    log=log_name, log_sha256=sha(log)))
    save()
    if rc:
        print(log.read_text()[-8000:], flush=True)
        raise SystemExit(rc)
    return log


def pack(name, source):
    stripped = OUTPUT / name
    subprocess.run(["strip", "-o", stripped, source], check=True)
    packed = stripped.with_suffix(".gz")
    packed.write_bytes(gzip.compress(stripped.read_bytes(), compresslevel=6, mtime=0))
    receipt["programs"][name] = dict(sha256=sha(stripped), gzip_sha256=sha(packed))
    save()
    return stripped


common = ["--locked", "--release", "-p", "cosmology"]
run("compile.log", ["cargo", "build", *common, "--example", NAME])
example = pack(NAME, SOURCE / "target/release/examples" / NAME)
initial = run("preflight.txt", [example, *flags, "preflight"])
run("preflight.json", [sys.executable, PACKET / "check.py", "--preflight", initial])
if not contact:
    records = run("compile-fixed-kick.log", ["cargo", "test", *common, "--example", "gas-blob",
                                            "--no-run", "--message-format=json"])
    messages = (json.loads(line) for line in records.read_text().splitlines() if line.startswith("{"))
    tests = [Path(m["executable"]) for m in messages if m.get("reason") == "compiler-artifact"
             and m.get("executable") and m["target"]["name"] == "gas-blob" and m["profile"]["test"]]
    if len(tests) != 1:
        raise SystemExit("Expected one fixed-gas test executable")
    pack("fixed-kick", tests[0])
verify_source(snapshot)
print((OUTPUT / "preflight.json").read_text(), flush=True)
