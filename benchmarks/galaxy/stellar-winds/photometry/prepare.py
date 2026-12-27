"""Stage fresh, offline per-case REANA inputs. Does not submit or contact the service."""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import tarfile

HERE = Path(__file__).resolve().parent
GALAXY = HERE.parents[1]
WHEEL = "170f0eb3fd127f3efc4af4be4d1987e39546833c6e82dfd706c93b7ecb560e0c"


def prepare(dest, sources, command, image):
    dest.mkdir(parents=True, exist_ok=False)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, path in sorted(sources.items()):
            data = path.read_bytes()
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    blob = buffer.getvalue()
    names = []
    for i, start in enumerate(range(0, len(blob), 3_499_999)):
        names.append(f"part.{i:03d}")
        (dest / names[-1]).write_bytes(blob[start:start+3_499_999])
    script = f"""set -eu
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMEXPR_NUM_THREADS=1
export MPLBACKEND=Agg PYTHONDONTWRITEBYTECODE=1
date -u > receipt
cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max >> receipt
cat part.* > pack
echo '{sha256(blob).hexdigest()}  pack' | sha256sum -c -
tar xf pack
python3 -B -m zipfile -e synphot.whl deps
export PYTHONPATH=$PWD/deps
mkdir output
rc=0
python3 -B stellar-winds/photometry/{command} > progress 2>&1 || rc=$?
tar czf report.tgz output
date -u >> receipt
echo status $rc >> receipt
tail -10 progress
exit "$rc"
"""
    (dest / "execute.sh").write_text(script)
    step = dict(name="photometry", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request="1", kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi",
                commands=["bash execute.sh"])
    spec = dict(version="0.9.0", inputs=dict(files=names + ["execute.sh"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["receipt", "progress", "report.tgz"]))
    (dest / "reana.yaml").write_text(json.dumps(spec, indent=2) + "\n")


def main(data, curve, references, wheel, dest):
    if sha256(wheel.read_bytes()).hexdigest() != WHEEL:
        raise ValueError("expected the recorded synphot 1.3.0 CPython 3.11 Linux wheel")
    runner = GALAXY.parents[1] / "scripts/reana_cases.py"
    image = re.search(r"^IMAGE = '([^']+)'", runner.read_text(), re.M)[1]
    files = [HERE.parent / f"{m}.py" for m in
             ("dust", "light", "measure", "sightlines", "starlight", "drawing")]
    files += [GALAXY / "bar/orbits.py"]
    files += [HERE / f"{m}.py" for m in ("common", "inputs", "audit", "spiral", "checks")]
    sources = {str(f.relative_to(GALAXY)): f for f in files}
    sources["synphot.whl"] = wheel
    for test in ("spectrum", "rotation", "aperture", "colours"):
        prepare(dest / test, sources, f"checks.py Checks.test_{test}", image)
    sources.update({"inputs/bc03.tar.gz": data / "bc03.tar.gz", "inputs/UVIS.zip": data / "UVIS.zip",
                    "inputs/src.tgz": references / "src.tgz", "inputs/mw31.dat": curve})
    prepare(dest / "audit", sources, "audit.py inputs inputs/mw31.dat inputs/src.tgz output", image)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("data", "curve", "references", "wheel", "dest"):
        parser.add_argument(arg, type=Path)
    main(**vars(parser.parse_args()))
