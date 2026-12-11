"""Verify the frozen REANA build and derive independent leaf packets."""
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from reana_cases import IMAGE, sha


directory = HERE / sys.argv[1]
build_dir = directory / "outputs"
build_path = build_dir / "build.json"
build = json.loads(build_path.read_text())
runtime = json.loads((build_dir / "runtime.json").read_text())
registration = ROOT / "benchmarks/gravity/gas-blob/registration.json"
if (build["source_revision"] != sys.argv[2] or build["registration_sha256"] != sha(registration)
        or build["snapshot_sha256"] != sha(directory / "snapshot.json")
        or build["runtime_sha256"] != sha(build_dir / "runtime.json")
        or runtime["snapshot_sha256"] != build["snapshot_sha256"] or runtime["image"] != IMAGE
        or runtime["machine"] != "x86_64" or "1.85.1" not in runtime["rustc"]
        or len(build["commands"]) != 5 or any(cmd["returncode"] for cmd in build["commands"])
        or "compiled parameters match the registration" not in (build_dir / "registration.log").read_text()):
    raise SystemExit("Build receipt or registration preflight failed")
for path, command in zip(("build.log", "compile-kick.log", "parameters.txt",
                          "registration.log", "kick-list.txt"), build["commands"]):
    if command["log_sha256"] != sha(build_dir / path):
        raise SystemExit("Build log digest mismatch: " + path)
for name in ("gravity", "control", "kick"):
    program = "gas-blob-kick" if name == "kick" else "gas-blob"
    data = build["programs"][program]
    packed = (build_dir / (program + ".gz")).read_bytes()
    if (hashlib.sha256(packed).hexdigest() != data["gzip_sha256"]
            or hashlib.sha256(gzip.decompress(packed)).hexdigest() != data["sha256"]
            or not gzip.decompress(packed).startswith(b"\x7fELF")):
        raise SystemExit("Changed build executable: " + program)
    dest = directory.parent / (directory.name + "-" + name)
    dest.mkdir()
    shutil.copyfile(HERE / "run.py", dest / "run.py")
    parts = []
    for i, start in enumerate(range(0, len(packed), 1024 * 1024)):
        part = f"program.part{i:03d}"
        (dest / part).write_bytes(packed[start:start + 1024 * 1024])
        parts.append(part)
    arguments = ["--ignored", "--exact", "tests::gas_kick_is_atomic_and_preserves_thermal_state"
                 ] if name == "kick" else [name]
    case = dict(case=name, source_revision=build["source_revision"],
                build_sha256=sha(build_path), registration_sha256=sha(registration),
                binary_sha256=data["sha256"], gzip_sha256=data["gzip_sha256"],
                arguments=arguments, parts=parts)
    (dest / "case.json").write_text(json.dumps(case, indent=2) + "\n")
    step = dict(name="run-" + name, environment=IMAGE, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1",
                kubernetes_memory_limit="2Gi", commands=["python3 run.py"])
    spec = {"version": "0.9.0", "inputs": {"files": ["run.py", "case.json", *parts]},
            "workflow": {"type": "serial", "specification": {"steps": [step]}},
            "outputs": {"files": ["outputs/run.json", "outputs/stdout.txt", "outputs/stderr.txt"]}}
    (dest / "reana.yaml").write_text(json.dumps(spec, indent=2) + "\n")
