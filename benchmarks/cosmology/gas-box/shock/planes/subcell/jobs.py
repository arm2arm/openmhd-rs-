"""Stage one independent job per control or archived state and a final decision job."""
import hashlib
import json
from pathlib import Path
import re
import shlex
import shutil

HERE = Path(__file__).resolve().parent
SAMPLE = HERE.parent/"sampling"
SHOCK = HERE.parents[1]
COLLISION = HERE.parents[3]/"coupled-box/material/collision"
ROWS = COLLISION/"strain/velocity/rows"
REMOTE = HERE.parents[5]/"reana/remote.py"
CASES = [f"gas-{n}-{a}" for n in (2048, 4096) for a in ("1.20", "1.35", "1.50")]
CASES += [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
CONTROLS = ("flux", "sharp", "fallback", "fractional")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(phase):
    if phase == "controls":
        for tag in CONTROLS:
            yield tag, ["python3", "-B", "controls.py", tag]
    elif phase == "cases":
        for tag in CASES:
            source = "observe.py" if tag.startswith("gas-") else "isolated.py"
            yield tag, ["python3", "-B", source, tag]
    elif phase == "decision":
        yield "verdict", ["python3", "-B", "decide.py", "verdict"]
    else:
        raise ValueError(phase)


def stage(destination, phase, command, image, archives=ROWS, records=HERE/"rows"):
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

    upload(HERE/"piece.py")
    upload(HERE/command[2])
    tag = command[-1]
    outputs = ["receipt", "progress"]
    if phase != "controls":
        outputs.append("summary.json")
    if phase == "cases" and tag.startswith("gas-"):
        n = tag.split("-")[1]
        upload(SAMPLE/"states"/(tag+".npz"))
        upload(SAMPLE/"provenance.json")
        upload(SAMPLE/"restrict.py")
        upload(SHOCK/"profile.py")
        upload(SHOCK.parent/"collapse/reference.py")
        for size in sorted({n, "4096"}):
            upload(SHOCK/"rows"/f"reference-{size}.json")
    elif phase == "cases":
        upload(archives/(tag+".txt.gz"))
        upload(ROWS/"provenance.json")
        for name in ("balance.py", "collision.py", "front.py", "strain/strain_collision.py",
                     "strain/velocity/velocity.py"):
            upload(COLLISION/name)
        upload(HERE/"controls.py")
        outputs.append("frames.json.gz")
    elif phase == "decision":
        for case in CASES:
            upload(records/(case+".json"))
            if case.startswith("collision-"):
                upload(records/(case+".frames.json.gz"))
        for step in ("controls", "cases"):
            upload(records/(step+".json"))
    steps += ["(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; "
              "python3 -V; sha256sum execute.sh) > receipt",
              "rc=0", shlex.join(command)+" > progress 2>&1 || rc=$?", "date -u >> receipt",
              'echo "status $rc" >> receipt', "sha256sum progress >> receipt"]
    if "frames.json.gz" in outputs:
        steps += ["if test -f frames.json; then gzip -n -6 -c frames.json > frames.json.gz; fi"]
    steps.extend(f"if test -f {name}; then sha256sum {name} >> receipt; fi" for name in outputs[2:])
    steps += ["cat receipt", 'exit "$rc"']
    (destination/"execute.sh").write_text("\n".join(steps)+"\n")
    files.append("execute.sh")
    step = dict(name="subcell", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi",
                commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=files),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (destination/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("controls", "cases", "decision"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archives", type=Path, default=ROWS)
    parser.add_argument("--records", type=Path, default=HERE/"rows")
    args = parser.parse_args()
    pinned = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$", REMOTE.read_text(), re.M)[1]
    for name, cmd in commands(args.phase):
        stage(args.destination/name, args.phase, cmd, pinned, args.archives, args.records)
        print(name, shlex.join(cmd))
