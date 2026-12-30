"""Stage the locked REANA test build from a clean commit. No local Cargo calls."""

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_linux_build import git, prepare, sha


def stage(directory):
    source = ROOT / "crates/galaxy-ism/src"
    files = [source / "lib.rs", source / "cooling.rs", source / "cooling_table.rs",
             *(source / "cooling_table").rglob("*.rs")]
    driver = (HERE / "build.py").read_bytes()
    if driver != git("show", "HEAD:" + (HERE / "build.py").relative_to(ROOT).as_posix()):
        raise ValueError("Commit the build driver before staging")
    prepare(directory, False, None, None)
    manifest = directory / "build-input.json"
    plan = json.loads(manifest.read_bytes())
    plan["files"] = {p.relative_to(ROOT).as_posix(): sha(p.read_bytes()) for p in files}
    tests = []
    for path in files:
        module = "cooling_table::tests::" + (path.stem + "::" if path.parent.name == "tests" else "")
        tests.extend(module + name for name in re.findall(r"#\[test\]\s+fn (\w+)\(", path.read_text()))
    plan["tests"] = sorted(tests)
    plan["format_first"] = False
    plan["drivers"]["build.py"] = sha(driver)
    (directory / "build.py").write_bytes(driver)
    raw = (json.dumps(plan, sort_keys=True, indent=2) + "\n").encode()
    manifest.write_bytes(raw)
    config = directory / "reana.yaml"
    spec = json.loads(config.read_bytes())
    spec["inputs"]["files"].append("build.py")
    step, = spec["workflow"]["specification"]["steps"]
    step["commands"] = ["timeout 2400 python3 -Bu build.py " + sha(raw)]
    spec["outputs"]["files"].append("unit.bin")
    config.write_text(json.dumps(spec, indent=2) + "\n")
    name = "om26-ct547-" + sha(raw)[:10] + "-build"
    (directory / "intent").write_text(name + "\n")
    print(f"Final cooling build plan {sha(raw)} with {len(tests)} controls")


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
