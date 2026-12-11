"""Verify and run one case or the gas-kick regression in a REANA leaf."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
from datetime import datetime, timezone


def sha(data):
    return hashlib.sha256(data).hexdigest()


case = json.loads(Path("case.json").read_text())
packed = b"".join(Path(name).read_bytes() for name in case["parts"])
if sha(packed) != case["gzip_sha256"]:
    raise SystemExit("Incorrect compressed executable digest")
binary = gzip.decompress(packed)
if sha(binary) != case["binary_sha256"] or binary[:4] != b"\x7fELF":
    raise SystemExit("Incorrect Linux executable digest or format")
exe = Path("program").absolute()
exe.write_bytes(binary)
exe.chmod(0o755)
out = Path("outputs")
out.mkdir()
env = dict(os.environ, RAYON_NUM_THREADS="1", OMP_NUM_THREADS="1",
           OPENBLAS_NUM_THREADS="1", RUST_TEST_THREADS="1")
start = datetime.now(timezone.utc).isoformat()
with (out / "stdout.txt").open("xb") as stdout, (out / "stderr.txt").open("xb") as stderr:
    rc = subprocess.run([exe, *case["arguments"]], env=env, stdout=stdout, stderr=stderr).returncode
meta = {**case, "command": ["./program", *case["arguments"]], "returncode": rc,
        "started_utc": start, "ended_utc": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
        "stdout_sha256": sha((out / "stdout.txt").read_bytes()),
        "stderr_sha256": sha((out / "stderr.txt").read_bytes())}
for key in ("cpu.max", "memory.max"):
    path = Path("/sys/fs/cgroup") / key
    if path.exists():
        meta[key] = path.read_text().strip()
(out / "run.json").write_text(json.dumps(meta, indent=2) + "\n")
print("Child exit status:", rc, flush=True)
print((out / "stderr.txt").read_text(), flush=True)
raise SystemExit(rc)
