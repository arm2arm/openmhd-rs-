"""Prepare, without submitting, one immutable REANA input set per C03 case."""
import argparse
import ast
import gzip
import hashlib
import io
import json
from pathlib import Path
import tarfile
import zipfile

from prerequisites import ARCHIVE, verify
from reduce import FREEZE, HERE, ROOT, campaign, digest, require
from run_c03_case import driver_fixture, driver_motion
from selection import check

SCRIPTS = Path(__file__).parent


def stage_readers():
    """Package the unchanged native readers and their Python dependencies."""
    roots = (SCRIPTS, HERE, HERE.parent / "alfven", HERE.parent / "advection", ROOT / "scripts", ROOT / "reana")
    files, todo = {}, ["segments"]
    while todo:
        name = todo.pop()
        if name in files:
            continue
        path = next((p / f"{name}.py" for p in roots if (p / f"{name}.py").is_file()), None)
        if path is None:
            continue
        raw = files[name] = path.read_bytes()
        for node in ast.parse(raw).body:
            if isinstance(node, ast.ImportFrom):
                todo.append(node.module)
            if isinstance(node, ast.Import):
                todo.extend(part.name for part in node.names)
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, raw in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name + ".py"), raw, compress_type=zipfile.ZIP_DEFLATED)
    return data.getvalue()


def materialize(root, row, phase, controls, targets=None):
    """Return the case specification, inputs and required output files."""
    source = root / "compatible"
    n = row["n"]
    require((n == 64) == (phase != "staging") and phase in ("staging", "probes", "timing", "accuracy"),
            "registered phase")
    inputs = {
        "runtime.gz": (source / "stage/math.gz").read_bytes(),
        "driver.gz": (source / "state/outputs/outputs/vortex.gz").read_bytes(),
        "case.py": (SCRIPTS / "run_case.py").read_bytes(),
    }
    label = "-"
    if row["id"].startswith("advection-"):
        field = driver_fixture(row).split(":")[1]
        path = targets / f"{field}-{n}.txt"
        label = f"{field}:{digest(path)}"
        with tarfile.open(ARCHIVE) as archive:
            old = json.load(archive.extractfile(f'phase0-1/runs/{row["id"]}/case.json'))
        require(old["targets"] == label, "pinned F02 midpoint")
        inputs["target.gz"] = gzip.compress(path.read_bytes(), mtime=0)
    prefix = {"probes": "cost-", "timing": "rate-"}.get(phase, "rec-")
    key = prefix + row["id"].replace("_", "-")
    case = dict(name=key, fixture=driver_fixture(row), n=n, threads=row["threads"], motion=driver_motion(row),
                cap_count=row["cap_count"], end=float(row["end_time"]), targets=label, matrix=row["id"],
                flag=controls["flag"], libm=controls["libm_sha256"], **controls["build"])
    outputs = ["run.json", "initial.gz", "trace.gz"]
    if phase in ("probes", "timing"):
        case["prefix"] = 4 if phase == "probes" else 32
        outputs.remove("initial.gz")
    if phase == "accuracy":
        case["segment_steps"] = check(controls)["segment_steps"]
        inputs["readers.zip"] = stage_readers()
    inputs["case.json"] = (json.dumps(case, sort_keys=True, indent=2) + "\n").encode()
    return key, inputs, outputs


def prepare(root, phase, targets, output):
    controls = verify(root)
    require(controls["passed"], "matched build, wave and restart controls")
    if phase in ("accuracy", "timing"):
        review = campaign(root, None)
        require(review["staging_passed"], "all staging and comparison gates")
    output.mkdir()
    for row in FREEZE["matrix"]:
        if (row["role"] == "accuracy") != (phase != "staging"):
            continue
        key, inputs, outputs = materialize(root, row, phase, controls, targets)
        folder = output / key
        folder.mkdir()
        for name, raw in inputs.items():
            (folder / name).write_bytes(raw)
        command = ("env PYTHONPATH=readers.zip " if phase == "accuracy" else "") + "python3 -B case.py"
        plan = dict(name=key, cpu=row["threads"], memory={8: "3Gi", 16: "8Gi", 32: "16Gi", 64: "32Gi"}[row["n"]],
                    command=command, outputs=outputs,
                    inputs={k: hashlib.sha256(v).hexdigest() for k, v in inputs.items()})
        print(json.dumps(plan, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("campaign", type=Path)
    parser.add_argument("phase", choices=("staging", "probes", "timing", "accuracy"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--targets", type=Path, help="directory with the six original F02 midpoint files")
    args = parser.parse_args()
    if args.phase == "staging" and args.targets is None:
        parser.error("--targets is required for staging")
    prepare(args.campaign, args.phase, args.targets, args.output)
