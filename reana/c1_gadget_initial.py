"""Generate and import a registered common GADGET-4 initial snapshot."""

import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

from c1_gadget_build import pin, runtime, verify_inputs
from gadget_snapshot import import_snapshot


def write(path, data):
    with path.open("xb") as stream:
        stream.write(data)


def run(inputs):
    case = json.loads((inputs / "initial-input.json").read_bytes())
    verify_inputs(inputs, case)
    geometry = case.get("geometry", dict(particles=32**3, scale_factor=0.015625, box_length=50.0,
                                         parameter_file="gadget_c1_box32.txt"))
    parameter_file = geometry["parameter_file"]
    if Path(parameter_file).name != parameter_file or parameter_file not in case["files"]:
        raise ValueError("different registered GADGET-4 parameter input")
    build = json.loads((inputs / "build.json").read_bytes())
    binary = gzip.decompress((inputs / "Gadget4.gz").read_bytes())
    if build["binary"] != case["binary"] or pin(binary) != case["binary"] \
            or build["input"]["commit"] != case["commit"]:
        raise ValueError("wrong independent GADGET-4 executable")
    if build["input"]["files"]["packages.json"] != case["files"]["packages.json"]:
        raise ValueError("different link and evolution package selection")
    workspace = Path("gadget-initial").resolve()
    workspace.mkdir()
    (workspace / "reference").mkdir()
    program = workspace / "Gadget4"
    write(program, binary)
    program.chmod(0o755)
    for name in (parameter_file, "output_scale_factors.txt"):
        shutil.copyfile(inputs / name, workspace / name)
    env, _, _, _ = runtime(inputs, workspace)
    command = ["mpiexec", "-n", "1", "./Gadget4", parameter_file, "6"]
    with Path("gadget.log").open("xb") as stream:
        process = subprocess.run(command, cwd=workspace, env=env, stdout=stream, stderr=subprocess.STDOUT)
    command_record = {"argv": command, "returncode": process.returncode, "log": pin(Path("gadget.log").read_bytes())}
    if process.returncode:
        return {"input": case, "command": command_record, "import": None}
    native = workspace / "reference/snapshot_ics_000.hdf5"
    if list(native.parent.glob("*.hdf5")) != [native]:
        raise ValueError("expected exactly one native initial HDF5 snapshot")
    count = geometry["particles"]
    particles, receipt = import_snapshot([native], commit=case["commit"], expected_count=count,
                                         expected_scale_factor=geometry["scale_factor"])
    body = native.read_bytes()
    if (receipt["source_shards"] != {native.name: {**pin(body), "particles": count}}
            or receipt["header"]["box_length"] != geometry["box_length"]):
        raise ValueError("different initial HDF5 bytes or registered box length")
    compressed = {"initial.hdf5.gz": gzip.compress(body, compresslevel=6, mtime=0),
                  "particles.csv.gz": gzip.compress(particles, compresslevel=6, mtime=0)}
    for name, data in compressed.items():
        write(Path(name), data)
    return {"input": case, "command": command_record, "import": receipt,
            "compressed": {name: pin(data) for name, data in compressed.items()}}


if __name__ == "__main__":
    result = run(Path(sys.argv[1]).resolve())
    with Path("initial.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, sort_keys=True, indent=2)
        stream.write("\n")
    raise SystemExit(result["import"] is None)
