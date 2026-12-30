"""Stage uncompressed solver inputs and the direct-temperature overlay. No Cargo calls."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_linux_build import DRIVERS, PART, SOURCES, dependencies, git, sha

REVISION = "798447dc40f4033c042206c1ff606581ae4f1fc2"


def stage(dest):
    files = {Path(p).name: git("show", REVISION + ":" + p) for p in DRIVERS}
    overlay = git("rev-parse", "HEAD").decode().strip()
    for name in ("build.py", "temperature.rs"):
        files[name] = git("show", overlay + ":" + (HERE / name).relative_to(ROOT).as_posix())
    plan = dict(revision=REVISION, overlay=overlay, archives={},
                drivers={k: sha(v) for k, v in files.items()})
    archives = {"source.tar": git("archive", "--format=tar", REVISION, "--", *SOURCES),
                "registry.tar": dependencies(git("show", REVISION + ":Cargo.lock"))}
    for key, raw in archives.items():
        parts = []
        for pos in range(0, len(raw), PART):
            name = f"{key}.part{pos // PART:03d}"
            files[name] = raw[pos:pos + PART]
            parts.append(name)
        plan["archives"][key] = dict(parts=parts, sha256=sha(raw))
    raw = (json.dumps(plan, sort_keys=True, indent=2) + "\n").encode()
    files["plan.json"] = raw
    image = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$",
                      files["remote.py"].decode(), re.M)[1]
    step = dict(name="temperature", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="4", kubernetes_cpu_limit="4", kubernetes_memory_limit="16Gi",
                commands=["timeout 2400 python3 -Bu build.py " + sha(raw)])
    spec = dict(version="0.9.0", inputs=dict(files=list(files)),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["build.json", "formatted.rs", "temperature.gz"]))
    dest.mkdir(parents=True, exist_ok=False)
    for name, blob in files.items():
        (dest / name).write_bytes(blob)
    (dest / "reana.yaml").write_text(json.dumps(spec, indent=2) + "\n")
    (dest / "intent").write_text("om26-t547-" + sha(raw)[:10] + "-build\n")
    print("Direct temperature plan", sha(raw))


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
