"""Stage immutable REANA children. All decompression and analysis stay on REANA."""
import hashlib
import json
from pathlib import Path
import shlex
import shutil
import sys

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
SHOCK = BASE.parent
TRIALS = ("32-1", "64-1", "64-2")
sys.path.insert(0, str(HERE.parents[5]/"scripts"))
from prepare_linux_build import prepare


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(destination):
    prepare(destination, False, "plane-work", "cosmology")
    plan = destination/"build-input.json"
    detail = json.loads(plan.read_text())
    shutil.copyfile(HERE/"build.py", destination/"build.py")
    detail["drivers"]["build.py"] = sha(HERE/"build.py")
    plan.write_text(json.dumps(detail, sort_keys=True, indent=2)+"\n")
    spec = destination/"reana.yaml"
    data = json.loads(spec.read_text())
    data["inputs"]["files"].append("build.py")
    data["workflow"]["specification"]["steps"][0]["commands"] = [
        "timeout 2700 python3 -Bu build.py "+sha(plan)]
    data["outputs"]["files"] = ["build.json", "build.log", "solver.gz", "unit.gz",
                                 "plane-work.rs", "inertia.rs"]
    spec.write_text(json.dumps(data, indent=2)+"\n")


def commands(phase, report=None):
    if phase == "readers":
        for tag in ("analytic", "baseline"):
            yield tag, ["python3", "-B", "shock/planes/inertia/reduce.py", tag]
    elif phase == "methods":
        for i, method in enumerate(report["tests"]):
            yield "method-"+str(i), ["./unit", "--exact", method, "--nocapture"]
        for tag, row in json.loads((HERE/"baselines.json").read_text())["runs"].items():
            yield tag, row["args"]
    elif phase == "profiles":
        for case in TRIALS:
            yield "affine-"+case, ["timeout", "1800", "./solver", "affine", *case.split("-")]
    elif phase == "reduce":
        yield "scores", ["python3", "-B", "shock/planes/inertia/reduce.py", ".", "profiles.json"]
    else:
        raise ValueError(phase)


def stage(destination, phase, command, image, binary_dir=None, measurements=None):
    destination.mkdir(parents=True, exist_ok=False)
    files = []
    steps = ["set -eu", "export RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1",
             "export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1"]

    def upload(path, target=None):
        if path.name in files:
            raise ValueError(path.name)
        files.append(path.name)
        shutil.copyfile(path, destination/path.name)
        steps.append(f"echo '{sha(path)}  {path.name}' | sha256sum -c -")
        if target:
            steps.append(f"cp {path.name} {target}/")

    outputs = ["receipt","progress"]
    if phase in ("readers","reduce"):
        steps.append("mkdir -p shock/planes/inertia shock/planes/layers shock/rows collapse")
        upload(HERE/"reduce.py","shock/planes/inertia")
        upload(BASE/"cold.py","shock/planes")
        upload(SHOCK/"profile.py","shock")
        upload(SHOCK.parent/"collapse/reference.py","collapse")
        upload(SHOCK/"rows/reference-4096.json","shock/rows")
        if command[-1] != "analytic":
            upload(BASE/"curvature.json","shock/planes")
            for case in TRIALS:
                upload(BASE/"layers"/f"curvature-{case}.txt.gz","shock/planes/layers")
        if phase == "reduce":
            upload(measurements/"profiles.json")
            for case in TRIALS:
                upload(measurements/f"affine-{case}.txt.gz")
            outputs.append("scores.json")
    else:
        report = json.loads((binary_dir/"build.json").read_text())
        name = "unit" if command[0]=="./unit" else "solver"
        archive = binary_dir/(name+".gz")
        digests = report["programs"][name]
        if sha(archive) != digests["gzip"]:
            raise ValueError("binary archive mismatch")
        upload(archive)
        steps += [f"gzip -dc {archive.name} > {name}", f"chmod +x {name}",
                  f"""echo '{digests["raw"]}  {name}' | sha256sum -c -"""]
        if phase == "profiles":
            outputs.append("profile.gz")
    steps += ["(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; "
              "sha256sum execute.sh) > receipt",
              "rc=0", shlex.join(command)+" > progress 2>&1 || rc=$?", "date -u >> receipt",
              'echo "status $rc" >> receipt', "sha256sum progress >> receipt"]
    if phase == "profiles":
        steps += ["gzip -n -6 -c progress > profile.gz", "sha256sum profile.gz >> receipt"]
    if phase == "reduce":
        steps += ["if test -f scores.json; then sha256sum scores.json >> receipt; fi"]
    steps += ["cat receipt", 'exit "$rc"']
    (destination/"execute.sh").write_text("\n".join(steps)+"\n")
    files.append("execute.sh")
    step = dict(name="inertia",environment=image,compute_backend="kubernetes",
                kubernetes_cpu_request="1",kubernetes_cpu_limit="1",kubernetes_memory_limit="2Gi",
                commands=["bash execute.sh"])
    spec = dict(version="0.9.0",inputs=dict(files=files),
                workflow=dict(type="serial",specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (destination/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    import argparse
    import re

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("build","readers","methods","profiles","reduce"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--binaries", type=Path)
    parser.add_argument("--rows", type=Path, default=HERE/"rows")
    args = parser.parse_args()
    if args.phase == "build":
        build(args.destination)
    else:
        script = HERE.parents[5]/"reana/remote.py"
        image = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$",
                          script.read_text(), re.M)[1]
        report = None
        if args.phase in ("methods","profiles"):
            if not args.binaries:
                parser.error("--binaries is required for executable jobs")
            report = json.loads((args.binaries/"build.json").read_text())
            if report["status"] != "finished":
                parser.error("build did not finish")
        for name, command in commands(args.phase, report):
            stage(args.destination/name, args.phase, command, image, args.binaries, args.rows)
            print(name, shlex.join(command))
