"""Stage uncompressed MPI build plans for REANA. Run from the repository root."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import sys

STUDY = Path("benchmarks/cosmology/cooling-tables/cii/expanding/mpi")


def digest(raw):
    return sha256(raw).hexdigest()


def git(*args):
    return sp.check_output(["git", *args])


def step(image, name, command, cpus, memory, inputs, outputs):
    job = dict(name=name, environment=image, compute_backend="kubernetes",
               kubernetes_memory_limit=memory, kubernetes_cpu_request=str(cpus),
               kubernetes_cpu_limit=str(cpus), commands=[command])
    spec = dict(version="0.9.0", inputs=dict(files=inputs),
                workflow=dict(type="serial", specification=dict(steps=[job])),
                outputs=dict(files=outputs))
    return json.dumps(spec, sort_keys=True, indent=2).encode()


def stage(base, dest):
    records = json.loads((STUDY / "runs.json").read_bytes())
    build = records["build"]
    raw = (base / "build-input.json").read_bytes()
    if digest(raw) != build["base_plan"]:
        raise ValueError("base plan")
    plan = json.loads(raw)
    parent, revision, image = plan["source_revision"], build["revision"], plan["image"]
    if image.split("@")[1] != records["image"]:
        raise ValueError("container digest")
    names = json.loads((base / "reana.yaml").read_bytes())["inputs"]["files"]
    if "prepare.py" not in names:
        names.append("prepare.py")
    prep = git("show", revision + ":" + str(STUDY / "prepare.py"))
    command = f"set -eu; echo '{digest(prep)}  prepare.py' | sha256sum -c -; python3 -Bu prepare.py"
    materialize = step(image, "materialize", command, 1, "2Gi", names, ["preparation.json"])
    changed = git("diff", "--name-only", parent, revision, "--",
                  "crates", "apps", "Cargo.toml", "Cargo.lock").decode().splitlines()
    if sorted(changed) != sorted(build["files"]):
        raise ValueError("unexpected build input changes")
    files, before = {}, {}
    for name in changed:
        content = git("show", revision + ":" + name)
        if digest(content) != build["files"][name]:
            raise ValueError("release mismatch " + name)
        files[name] = content.decode()
        before[name] = (digest(git("show", parent + ":" + name))
                        if git("ls-tree", parent, "--", name) else None)
    payload = dict(files=files, base=before, revision=revision, format=False)
    raw = json.dumps(payload, indent=2, sort_keys=True).encode()
    driver = git("show", revision + ":" + str(STUDY / "build.py"))
    if digest(driver) != build["driver"] or digest(raw) != build["plan"]:
        raise ValueError("overlay digest")
    stem = "mpicarbon-rel1"
    worker, overlay = stem + ".py", stem + "-source.json"
    command = (f"set -eu; echo '{digest(driver)}  {worker}' | sha256sum -c -; "
               f"timeout 1800 python3 -Bu {worker} {stem} {digest(raw)}")
    output = [stem + "-report.json", stem + "-solver.xz"]
    spec = step(image, "compile", command, 4, "16Gi", [worker, overlay], output)
    if digest(spec) != records["spec_sha256"]:
        raise ValueError("workflow digest")
    dest.mkdir(parents=True, exist_ok=False)
    for name, value in [(worker, driver), (overlay, raw), (stem + "-spec.yaml", spec)]:
        (dest / name).write_bytes(value)
    for name, value in [("prepare.py", prep), ("materialize.yaml", materialize)]:
        target = base / name
        if target.exists() and target.read_bytes() != value:
            raise ValueError("preserve existing " + name)
        target.write_bytes(value)
    print("Staged", revision, "on top of", parent)


if __name__ == "__main__":
    stage(Path(sys.argv[1]), Path(sys.argv[2]))
