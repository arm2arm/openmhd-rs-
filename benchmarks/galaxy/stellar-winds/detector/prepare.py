#!/usr/bin/env python3
"""Stage small independent checks for REANA. This command makes no submissions."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile

HERE = Path(__file__).resolve().parent
CASES = ("preflight", "photometry", "psf", "sampling", "noise", "products")
EE = "wfc3uvis2_aper_007_syn.csv"


def package():
    paths = [HERE / name for name in ("response.py", "camera.py", "observe.py", "checks.py")]
    paths.extend(HERE.parent / name for name in ("light.py", "measure.py"))
    paths.append(HERE.parents[1] / "bar" / "orbits.py")
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as archive:
        for path in paths:
            raw = path.read_bytes()
            info = tarfile.TarInfo(path.relative_to(HERE.parents[1]).as_posix())
            info.size = len(raw)
            archive.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def stage(root, cal, image):
    source = package()
    for case in CASES:
        work = root / case
        work.mkdir(parents=True, exist_ok=False)
        inputs = {"source.tar": source}
        if case in ("psf", "photometry", "products"):
            inputs[EE] = (cal / EE).read_bytes()
        if case in ("photometry", "products"):
            with (cal / "UVIS.zip").open("rb") as f:
                while chunk := f.read(3_500_000):
                    inputs[f"part{len(inputs):03d}"] = chunk
        script = """set -eu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export VECLIB_MAXIMUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
exec >receipt 2>&1
date -u
uname -m
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true
"""
        for name, data in inputs.items():
            (work / name).write_bytes(data)
            script += f"echo '{sha256(data).hexdigest()}  {name}' | sha256sum -c -\n"
        script += "sha256sum source.tar\ntar xf source.tar\n"
        if case in ("photometry", "products"):
            script += "cat part* > UVIS.zip\n"
        script += """export PYTHONPATH="$PWD/stellar-winds/detector"
python3 -B -c 'import sys, checks, numpy, scipy, astropy; print(sys.version, numpy.__version__, scipy.__version__, astropy.__version__)'
"""
        if case != "preflight":
            script += f"python3 -B stellar-winds/detector/checks.py {case} .\n"
        script += "echo PASS\n"
        (work / "execute.sh").write_text(script)
        step = dict(name="detector-" + case, environment=image, compute_backend="kubernetes",
                    kubernetes_memory_limit="2Gi", kubernetes_cpu_request="1",
                    kubernetes_cpu_limit="1", commands=["bash execute.sh"])
        spec = dict(version="0.9.0", inputs={"files": [*inputs, "execute.sh"]},
                    workflow={"type": "serial", "specification": {"steps": [step]}},
                    outputs={"files": ["receipt"]})
        (work / "reana.yaml").write_text(json.dumps(spec, indent=2))
    print("source.tar", sha256(source).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("calibration", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--image", required=True, help="project's pinned REANA image")
    args = parser.parse_args()
    stage(args.out, args.calibration, args.image)
