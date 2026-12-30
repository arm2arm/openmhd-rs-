"""One dependent MPI trace reduction for each resolution, no new solver runs."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from collect import collect, digest, read


def stage(base, side):
    label, seeds = {32: ("low-", (17,)), 64: ("", (17, 18, 19))}[side]
    plan = {}
    files = {}
    for mode in ("zero", "fine"):
        for n in (27, 54):
            for seed in seeds:
                name = f"pair-{label}{mode}-{n}-{seed}"
                r = collect(base, name)
                plan[name] = dict(side=side, seed=seed, background=mode, steps=n,
                                  epochs=[t["a"] for t in r["volume"]["history"]],
                                  progress=r["progress"], receipt=r["receipt_sha256"],
                                  run=r["run"])
                files[name+".log"] = base/name/"out/progress"
    output = base/f"timing-{side}"
    output.mkdir()
    for target, trace in files.items():
        shutil.copyfile(trace, output/target)
    shutil.copyfile(HERE/"timing.py", output/"timing.py")
    manifest = output/"timing-input.json"
    manifest.write_text(json.dumps(plan, sort_keys=True, indent=2)+"\n")
    action = f"timeout 300 python3 -Bu timing.py {digest(manifest)} {digest(output/'timing.py')}"
    step = dict(name="paired-mpi", environment=read(base/"mpi/build-input.json")["image"],
                compute_backend="kubernetes", kubernetes_cpu_request="1",
                kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi", commands=[action])
    inputs = ["timing.py", manifest.name, *files]
    spec = dict(version="0.9.0", inputs=dict(files=inputs),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["timing.json", "intervals.csv"]))
    (output/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    identity = sha256(action.encode()).hexdigest()
    (output/"intent").write_text(f"om26-uv-{identity[:10]}-timing-{side}\n")
    print(output)


def package(base, side, dest):
    folder = base/f"timing-{side}"
    inputs, report = folder/"timing-input.json", folder/"out/timing.json"
    r = read(report)
    job = read(folder/"done")
    if not (job["status"] == "finished" and r["plan"] == digest(inputs)
            and digest(report) in (folder/"logs.last").read_text()
            and r["source"] == digest(folder/"timing.py") == digest(HERE/"timing.py")
            and digest(folder/"out/intervals.csv") == r["intervals"]):
        raise ValueError("unverified MPI comparison")
    dest.mkdir(parents=True, exist_ok=True)
    for path in (inputs, report, folder/"out/intervals.csv"):
        shutil.copyfile(path, dest/path.name)
    (dest/"receipt.json").write_text(json.dumps(dict(run=job, timing=digest(report)),
                                                indent=2, sort_keys=True)+"\n")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        stage(Path(sys.argv[1]), int(sys.argv[2]))
    else:
        package(Path(sys.argv[1]), int(sys.argv[2]), Path(sys.argv[3]))
