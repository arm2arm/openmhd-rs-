"""Stage uncompressed overlay files and a REANA restart specification from the release receipt."""
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess as sp
import sys


def git(*args):
    return sp.check_output(["git", *args])


def digest(content):
    return sha256(content).hexdigest()


def stage(directory: Path):
    study = Path("benchmarks/cosmology/cooling-tables/cii/expanding")
    evidence = json.loads((study / "runs.json").read_bytes())
    build = evidence["build"]
    parent, revision = build["base_revision"], build["revision"]
    inventory = ("crates", "apps", "Cargo.toml", "Cargo.lock")
    changed = git("diff", "--name-only", parent, revision, "--", *inventory).decode().splitlines()
    if sorted(changed) != sorted(build["files"]):
        raise ValueError("unexpected source changes")
    files, before = {}, {}
    for name in changed:
        content = git("show", revision + ":" + name)
        if digest(content) != build["files"][name]:
            raise ValueError("release mismatch " + name)
        files[name] = content.decode()
        before[name] = (digest(git("show", parent + ":" + name))
                        if git("ls-tree", parent, "--", name) else None)
    tests = {k: v["tests"] for k, v in build["programs"].items()}
    payload = dict(files=files, base=before, tests=tests, revision=revision, format=False)
    raw = json.dumps(payload, indent=2, sort_keys=True).encode()
    driver = git("show", revision + ":" + str(study / "build.py"))
    if digest(driver) != build["driver"] or digest(raw) != build["plan"]:
        raise ValueError("overlay digest")
    source = git("show", parent + ":reana/remote.py").decode()
    image = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$", source, re.M)[1]
    if image.split("@")[1] != evidence["image"]:
        raise ValueError("container digest")
    stem = "carbon-rel2"
    worker, overlay = stem + ".py", stem + "-source.json"
    command = (f"set -eu; echo '{digest(driver)}  {worker}' | sha256sum -c -; "
               f"timeout 1800 python3 -Bu {worker} {stem} {digest(raw)}")
    output = [stem + "-report.json", *(stem + "-" + k + ".xz" for k in sorted(tests))]
    step = dict(name="compile", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="4", kubernetes_cpu_limit="4",
                kubernetes_memory_limit="16Gi", commands=[command])
    plan = dict(version="0.9.0", inputs=dict(files=[worker, overlay]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=output))
    spec = json.dumps(plan, sort_keys=True, indent=2).encode()
    if digest(spec) != evidence["spec_sha256"]:
        raise ValueError("workflow digest")
    directory.mkdir(parents=True, exist_ok=False)
    for name, value in [(worker, driver), (overlay, raw), (stem + "-spec.yaml", spec)]:
        (directory / name).write_bytes(value)
    print("Staged", revision, "on top of", parent)


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
