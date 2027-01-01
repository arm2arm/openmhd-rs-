"""One uncompressed staging packet per REANA control, native history or combined verdict."""
import hashlib
import io
import json
from pathlib import Path
import re
import shlex
import tarfile

HERE = Path(__file__).resolve().parent
PREVIOUS = HERE.parent
OLD = PREVIOUS.parent
BASE = OLD.parent
COLLISION = HERE.parents[6]/"coupled-box/material/collision"
REMOTE = HERE.parents[8]/"reana/remote.py"
CASES = [f"collision-{n}-{r}" for n in (64, 128, 256) for r in (16, 32)]
CONTROLS = ("sharp", "translation", "riemann", "edges", "limiter")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def commands(phase):
    if phase == "controls":
        for tag in CONTROLS:
            yield tag, ["python3", "-B", "check_flux.py", tag]
    elif phase == "cases":
        for tag in CASES:
            yield tag, ["python3", "-B", "evaluate.py", tag]
    elif phase == "decision":
        yield "verdict", ["python3", "-B", "decide.py", "verdict"]
    else:
        raise ValueError(phase)


def stage(destination, phase, command, image, archives, records):
    destination.mkdir(parents=True, exist_ok=False)
    tag = command[-1]
    packet = destination/"packet.tar"
    parts = {command[2]: HERE/command[2], "piece.py": BASE/"piece.py"}
    if phase != "decision":
        parts.update({"jump.py": PREVIOUS/"jump.py", "solver.py": HERE/"solver.py", "controls.py": BASE/"controls.py"})
    if phase == "cases":
        for filename in ("balance.py", "collision.py", "front.py", "strain/strain_collision.py",
                         "strain/velocity/velocity.py"):
            parts[Path(filename).name] = COLLISION/filename
        parts.update({"isolated.py": BASE/"isolated.py", "score.py": OLD/"score.py",
                      "material.py": OLD/"material.py", "replay.py": PREVIOUS/"replay.py",
                      "history.py": PREVIOUS/"history.py",
                      "history.gz": archives/tag/"observed.txt.gz",
                      "original.json": OLD/"rows"/(tag+".json"),
                      "receipts.json": OLD/"rows/cases.json"})
    if phase == "decision":
        for name in CASES+["controls", "cases"]:
            parts[name+".json"] = records/(name+".json")
    with tarfile.open(packet, "w") as archive:
        for name, path in sorted(parts.items()):
            contents = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
    steps = ["set -eu", "export RUST_TEST_THREADS=1 RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1",
             "export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1",
             f"echo '{sha(packet)}  packet.tar' | sha256sum -c -", "tar -xf packet.tar",
             "(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max; "
             "python3 -V; sha256sum execute.sh packet.tar) > receipt",
             "rc=0", shlex.join(command)+" > progress 2>&1 || rc=$?", "date -u >> receipt",
             'echo "status $rc" >> receipt', "sha256sum progress >> receipt"]
    outputs = ["receipt", "progress"]
    if phase != "controls":
        outputs.append("summary.json")
    if phase == "cases":
        outputs.append("trace.json.gz")
        steps += ["if test -f trace.json; then gzip -n -6 -c trace.json > trace.json.gz; fi"]
    steps.extend(f"if test -f {name}; then sha256sum {name} >> receipt; fi" for name in outputs[2:])
    steps += ["cat receipt", 'exit "$rc"']
    (destination/"execute.sh").write_text("\n".join(steps)+"\n")
    step = dict(name="flux", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi",
                commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=["packet.tar", "execute.sh"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (destination/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("controls", "cases", "decision"))
    parser.add_argument("destination", type=Path)
    parser.add_argument("--archives", type=Path)
    parser.add_argument("--records", type=Path, default=HERE/"rows")
    args = parser.parse_args()
    pinned = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$", REMOTE.read_text(), re.M)[1]
    for name, cmd in commands(args.phase):
        stage(args.destination/name, args.phase, cmd, pinned, args.archives, args.records)
        print(name, shlex.join(cmd))
