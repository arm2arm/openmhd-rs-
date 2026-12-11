"""Derive the small gas-blob build packet from the repository REANA freezer."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).absolute().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import prepare_reana as freezer
from reana_cases import IMAGE, sha


dest = HERE / sys.argv[1]
original_allowed = freezer.allowed
files = {"Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "reana/remote.py"}
prefixes = ("crates/", "apps/", "benchmarks/gravity/gas-blob/")
freezer.allowed = lambda name: original_allowed(name) and (
    name in files or name.startswith(prefixes)
)
freezer.prepare(dest, minimal=True, compact_history=True)
snapshot_path = dest / "snapshot.json"
snapshot = json.loads(snapshot_path.read_text())
if snapshot["dirty_status"] or snapshot["source_revision"] != sys.argv[2]:
    raise SystemExit("Expected exact clean source revision")
shutil.copyfile(HERE / "build.py", dest / "build.py")
snapshot["upload_sha256"]["build.py"] = sha(dest / "build.py")
steps = []
for name, command in (("prepare-pinned-rust", "python3 remote.py prepare"),
                      ("build-and-check-registration", "python3 build.py")):
    steps.append({
        "name": name, "environment": IMAGE, "compute_backend": "kubernetes",
        "kubernetes_cpu_request": "2", "kubernetes_cpu_limit": "2",
        "kubernetes_memory_limit": "4Gi", "commands": [command],
    })
spec = {
    "version": "0.9.0", "inputs": {"files": ["snapshot.json", *sorted(snapshot["upload_sha256"])]},
    "workflow": {"type": "serial", "specification": {"steps": steps}},
    "outputs": {"files": ["outputs/runtime.json", "outputs/build.json", "outputs/build.log",
                          "outputs/compile-kick.log", "outputs/parameters.txt",
                          "outputs/registration.log", "outputs/kick-list.txt",
                          "outputs/gas-blob.gz", "outputs/gas-blob-kick.gz"]},
}
workflow = dest / "reana.yaml"
workflow.write_text(json.dumps(spec, indent=2) + "\n")
snapshot["workflow_sha256"] = sha(workflow)
snapshot_path.write_text(json.dumps(snapshot, indent=2) + "\n")
