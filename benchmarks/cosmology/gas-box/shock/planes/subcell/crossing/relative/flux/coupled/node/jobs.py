"""One REANA workflow per control, independent history or final decision."""
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import tarfile

HERE = Path(__file__).resolve().parent
COUPLED = HERE.parent
FLUX = COUPLED.parent
PREVIOUS = FLUX.parent
OLD = PREVIOUS.parent
BASE = OLD.parent
COLLISION = HERE.parents[8]/"coupled-box/material/collision"
REMOTE = HERE.parents[10]/"reana/remote.py"
CASES = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
CONTROLS = ("limiter",)
METHODS = {"linear": "node::exact", "response": "node::translated", "invalid": "node::reject",
           "native": "coupled::native", "translated": "coupled::translated",
           "reject": "coupled::reject", "impulses": "tests::collision_impulses_cancel_pairwise",
           "boost": "tests::strain_velocity_first_step_energy_and_boost"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(phase):
    if phase == "controls":
        for tag in CONTROLS:
            yield tag, ["python3", "-B", "check_flux.py", tag]
    elif phase == "methods":
        for tag, method in METHODS.items():
            yield tag, ["./unit", "--exact", "material::collision::"+method, "--nocapture"]
    elif phase == "cases":
        for tag in CASES:
            yield tag, ["python3", "-B", "observe.py", tag]
    elif phase == "decision":
        yield "verdict", ["python3", "-B", "decide.py", "verdict"]
    else:
        raise ValueError(phase)


def stage(destination, phase, command, image, archives, records, binary):
    destination.mkdir(parents=True, exist_ok=False)
    tag = command[-1]
    packet = destination/"packet.tar"
    parts = {"piece.py": BASE/"piece.py"}
    if phase in ("controls", "cases"):
        parts.update({"jump.py": PREVIOUS/"jump.py", "solver.py": FLUX/"solver.py",
                      "controls.py": BASE/"controls.py"})
    if phase == "controls":
        parts.update({"check_flux.py": FLUX/"check_flux.py"})
    elif phase == "cases":
        for filename in ("balance.py", "collision.py", "front.py", "strain/strain_collision.py",
                         "strain/velocity/velocity.py"):
            parts[Path(filename).name] = COLLISION/filename
        parts.update({"isolated.py": BASE/"isolated.py", "score.py": OLD/"score.py",
                      "material.py": OLD/"material.py", "replay.py": PREVIOUS/"replay.py",
                      "history.py": PREVIOUS/"history.py", "evaluate.py": FLUX/"evaluate.py",
                      "audit.py": COUPLED/"audit.py", "couple.py": COUPLED/"couple.py",
                      "observe.py": HERE/"observe.py", "split.py": HERE/"split.py",
                      "coupled.json": COUPLED/"rows"/(tag+".json"),
                      "coupled_jobs.json": COUPLED/"rows/cases.json",
                      "history.gz": archives/tag/"observed.txt.gz",
                      "original.json": OLD/"rows"/(tag+".json"),
                      "receipts.json": OLD/"rows/cases.json",
                      "flux.json": FLUX/"rows"/(tag+".json"),
                      "prior.json": FLUX/"rows/cases.json"})
    elif phase == "decision":
        parts["decide.py"] = HERE/"decide.py"
        for name in CASES+["controls", "methods", "cases", "build"]:
            parts[name+".json"] = records/(name+".json")
    with tarfile.open(packet, "w") as archive:
        for name, path in sorted(parts.items()):
            contents = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
    files = ["packet.tar", "execute.sh"]
    steps = ["set -eu", "export RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1",
             "export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1",
             f"echo '{sha(packet)}  packet.tar' | sha256sum -c -", "tar -xf packet.tar"]
    extra = ""
    if phase in ("methods", "cases"):
        build = json.loads((binary/"build.json").read_bytes())
        program = build["programs"]["unit"]
        if build["status"] != "finished" or sha(binary/"unit.gz") != program["gzip"]:
            raise ValueError("unverified release")
        if phase == "methods" and command[2] not in build["tests"]:
            raise ValueError("missing test")
        with (binary/"unit.gz").open("rb") as source:
            index = 0
            while data := source.read(2_000_000):
                name = f"program.part{index:03d}"
                files.append(name)
                (destination/name).write_bytes(data)
                index += 1
        steps += ["cat program.part* > unit.gz", f"echo '{program['gzip']}  unit.gz' | sha256sum -c -",
                  "gzip -dc unit.gz > unit", "chmod +x unit",
                  f"echo '{program['raw']}  unit' | sha256sum -c -"]
        extra = " unit"
    steps += ["(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; "
              "python3 -V; sha256sum execute.sh packet.tar"+extra+") > receipt",
              "rc=0", shlex.join(command)+" > progress 2>&1 || rc=$?", "date -u >> receipt",
              'echo "status $rc" >> receipt', "sha256sum progress >> receipt"]
    outputs = ["receipt", "progress"]
    if phase in ("cases", "decision"):
        outputs.append("summary.json")
    if phase == "cases":
        outputs.append("trace.json.gz")
        steps += ["if test -f trace.json; then gzip -n -6 -c trace.json > trace.json.gz; fi"]
    steps.extend(f"if test -f {name}; then sha256sum {name} >> receipt; fi" for name in outputs[2:])
    steps += ["cat receipt", 'exit "$rc"']
    (destination/"execute.sh").write_text("\n".join(steps)+"\n")
    step = dict(name="coupled", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi",
                commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=files),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (destination/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("controls", "methods", "cases", "decision"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--records", type=Path, default=HERE/"rows")
    args = parser.parse_args()
    pinned = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$", REMOTE.read_text(), re.M)[1]
    for name, cmd in commands(args.phase):
        stage(args.destination/name, args.phase, cmd, pinned, args.archives, args.records, args.binary)
        print(name, shlex.join(cmd))
