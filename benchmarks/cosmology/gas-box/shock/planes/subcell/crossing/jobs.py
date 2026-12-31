"""Stage concurrent per-test, per-history and final decision REANA jobs."""
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import shutil
import tarfile

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
COLLISION = HERE.parents[4]/"coupled-box/material/collision"
ROWS = COLLISION/"strain/velocity/rows"
REMOTE = HERE.parents[6]/"reana/remote.py"
CASES = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
CONTROLS = ("flux", "sharp", "fallback", "fractional", "complete", "translated", "degenerate")
METHODS = {"grid": "collision_grid_and_frame_inventory", "impulses": "collision_impulses_cancel_pairwise",
           "boost": "strain_velocity_first_step_energy_and_boost"}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(phase):
    if phase == "controls":
        for i, tag in enumerate(CONTROLS):
            yield tag, ["python3", "-B", "controls.py" if i < 4 else "check_material.py", tag]
    elif phase == "methods":
        for name, method in METHODS.items():
            yield name, ["./unit", "--exact", "material::collision::tests::"+method, "--nocapture"]
    elif phase == "cases":
        for tag in CASES:
            yield tag, ["python3", "-B", "window.py", tag]
    elif phase == "decision":
        yield "verdict", ["python3", "-B", "decide.py", "verdict"]
    else:
        raise ValueError(phase)


def stage(destination, phase, command, image, archives, records, binary):
    destination.mkdir(parents=True, exist_ok=False)
    files = []
    steps = ["set -eu", "export RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1",
             "export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1"]

    def upload(path, name=None):
        target = name or path.name
        if target in files:
            raise ValueError(target)
        files.append(target)
        shutil.copyfile(path, destination/target)
        steps.append(f"echo '{sha(path)}  {target}' | sha256sum -c -")

    tag = command[-1]
    outputs = ["receipt", "progress"]
    if phase == "decision":
        upload(BASE/"piece.py")
        upload(HERE/"decide.py")
        for case in CASES:
            upload(records/(case+".json"))
        for step in ("controls", "methods", "cases"):
            upload(records/(step+".json"))
        # Small JSON products arrive in one raw packet to limit API round trips.
        packet = destination/"summaries.tar"
        with tarfile.open(packet, "w") as archive:
            for file in files:
                contents = (destination/file).read_bytes()
                info = tarfile.TarInfo(file)
                info.size = len(contents)
                archive.addfile(info, io.BytesIO(contents))
        files[:] = [packet.name]
        steps[3:3] = [f"echo '{sha(packet)}  summaries.tar' | sha256sum -c -", "tar -xf summaries.tar"]
        outputs.append("summary.json")
    if phase in ("controls", "cases"):
        for path in (BASE/"piece.py", BASE/"controls.py", HERE/"material.py"):
            upload(path)
        if phase == "controls" and command[2] == "check_material.py":
            upload(HERE/"check_material.py")
    if phase in ("methods", "cases"):
        build = json.loads((binary/"build.json").read_bytes())
        program = build["programs"]["unit"]
        if build["status"] != "finished" or sha(binary/"unit.gz") != program["gzip"]:
            raise ValueError("observer executable mismatch")
        if phase == "methods" and command[2] not in build["tests"]:
            raise ValueError("unknown method")
        if phase == "methods":
            upload(binary/"unit.gz")
        else:
            # Limit transfer size without altering the remotely archived executable.
            with (binary/"unit.gz").open("rb") as source:
                index = 0
                while data := source.read(2_000_000):
                    name = f"observer.part{index:03d}"
                    files.append(name)
                    (destination/name).write_bytes(data)
                    index += 1
            steps += ["cat observer.part* > unit.gz",
                      f"echo '{program['gzip']}  unit.gz' | sha256sum -c -"]
        steps += ["gzip -dc unit.gz > unit", "chmod +x unit",
                  f"""echo '{program["raw"]}  unit' | sha256sum -c -"""]
    if phase == "cases":
        upload(HERE/"window.py")
        upload(HERE/"score.py")
        upload(BASE/"isolated.py")
        upload(archives/(tag+".txt.gz"))
        upload(ROWS/"provenance.json")
        for name in ("balance.py", "collision.py", "front.py", "strain/strain_collision.py",
                     "strain/velocity/velocity.py"):
            upload(COLLISION/name)
        outputs += ["summary.json", "trace.json.gz", "observed.txt.gz"]
    steps += ["(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; "
              "python3 -V; sha256sum execute.sh) > receipt",
              "rc=0", shlex.join(command)+" > progress 2>&1 || rc=$?", "date -u >> receipt",
              'echo "status $rc" >> receipt', "sha256sum progress >> receipt"]
    for file in ("trace.json", "observed.txt"):
        if file+".gz" in outputs:
            steps += [f"if test -f {file}; then gzip -n -6 -c {file} > {file}.gz; fi"]
    steps.extend(f"if test -f {name}; then sha256sum {name} >> receipt; fi" for name in outputs[2:])
    steps += ["cat receipt", 'exit "$rc"']
    (destination/"execute.sh").write_text("\n".join(steps)+"\n")
    files.append("execute.sh")
    step = dict(name="crossing", environment=image, compute_backend="kubernetes",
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
    parser.add_argument("--archives", type=Path, default=ROWS)
    parser.add_argument("--records", type=Path, default=HERE/"rows")
    parser.add_argument("--binary", type=Path)
    args = parser.parse_args()
    pinned = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$", REMOTE.read_text(), re.M)[1]
    for name, cmd in commands(args.phase):
        stage(args.destination/name, args.phase, cmd, pinned, args.archives, args.records, args.binary)
        print(name, shlex.join(cmd))
