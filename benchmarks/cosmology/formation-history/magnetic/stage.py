"""Stage the dense cases as independent REANA jobs from a verified MPI build."""
import argparse
import io
import json
from pathlib import Path
import tarfile

from compare import configurations, digest, emit, require


HERE = Path(__file__).resolve().parent
COSMOLOGY = HERE.parents[1]
SOURCES = {
    "execute.py": HERE/"execute.py",
    "run.py": HERE/"run.py",
    "baseline.py": COSMOLOGY/"gas-box/magnetic/divided/run.py",
    "audit.py": COSMOLOGY/"source-driver-mpi/audit.py",
    "checkpoint.py": COSMOLOGY/"source-driver-mpi/checkpoint.py",
    "mpi_runtime.py": HERE.parents[3]/"reana/m3/mpi_runtime.py",
}


def plan_for(name, configuration, build, files):
    ranks, action, seed, mode, first = configuration
    return dict(case=name, source=build["revision"], build=build["plan"], binary=build["solver"],
                method=None, parts=[key for key in files if key.startswith("part")],
                cpu=4, memory="6Gi", ranks=ranks, args=[], action=action, seed=seed, mode=mode,
                first=first, wheels=build["wheels"], inputs={k: digest(v) for k, v in files.items()})


def stage(dest, image, plan, files):
    dest.mkdir()
    raw = emit(plan)
    (dest/"plan.json").write_bytes(raw)
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for name, data in {**files, "plan.json": raw}.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            archive.addfile(item, io.BytesIO(data))
    payload = buf.getvalue()
    parts = []
    for i in range(0, len(payload), 1150000):
        name = f"packet{len(parts):02d}"
        (dest/name).write_bytes(payload[i:i+1150000])
        parts.append(name)
    command = (f"cat packet* > input.tar && echo '{digest(payload)}  input.tar' | sha256sum -c - && "
               f"python3 -m tarfile -e input.tar . && timeout 2100 python3 -Bu execute.py {digest(raw)}")
    step = dict(name=plan["case"], environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request=str(plan["cpu"]), kubernetes_cpu_limit=str(plan["cpu"]),
                kubernetes_memory_limit=plan["memory"], commands=[command])
    spec = dict(version="0.9.0", inputs=dict(files=parts),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["result.json", "log", "physical.bin"]))
    (dest/"reana.yaml").write_bytes(emit(spec))
    print(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build_folder", type=Path)
    parser.add_argument("output", type=Path, help="new staging directory")
    args = parser.parse_args()
    base = args.build_folder/"mpi"
    raw = (base/"build-input.json").read_bytes()
    meta = json.loads(raw)
    build = json.loads((base/"out/build.json").read_bytes())
    require(build["status"] == "finished" and build["plan"] == digest(raw) and
            build["revision"] == meta["source_revision"] and
            all(c["status"] == c["warnings"] == 0 for c in build["commands"]), "verified build")
    files = {name: path.read_bytes() for name, path in SOURCES.items()}
    require(digest(files["mpi_runtime.py"]) == meta["drivers"]["mpi_runtime.py"], "MPI runtime")
    solver = (base/"out/solver.gz").read_bytes()
    require(digest(solver) == build["solver"]["gz"], "solver archive")
    for j, i in enumerate(range(0, len(solver), 1800000)):
        files["part"+str(j)] = solver[i:i+1800000]
    reference = json.loads((HERE/"cases.json").read_bytes())
    plans = []
    for name, config in configurations():
        plan = plan_for(name, config, build, files)
        if reference["revision"] == plan["source"] and reference["binary"] == plan["binary"]["raw"]:
            require(digest(emit(plan)) == reference["cases"][name]["plan"], "changed inputs for "+name)
        plans.append(plan)
    args.output.mkdir()
    for plan in plans:
        stage(args.output/plan["case"], meta["image"], plan, files)


if __name__ == "__main__":
    main()
