#!/usr/bin/env python3
"""Stage fresh REANA input packages. No scheduling or local simulation."""
import argparse
import hashlib
import io
import json
import lzma
from pathlib import Path
import re
import shlex
import tarfile

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]


def runtime(root):
    """Minimal runtime from the Linux MPICH wheel's data/data directory."""
    data = io.BytesIO()
    names = {"bin/mpiexec", "bin/hydra_pmi_proxy", "lib/libmpi.so.12"}
    with tarfile.open(fileobj=data, mode="w", format=tarfile.USTAR_FORMAT) as out:
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if (name in names or name.startswith("lib/mpich/")) and path.is_file():
                names.discard(name)
                content = path.read_bytes()
                info = tarfile.TarInfo(name)
                info.mode, info.size = 0o755, len(content)
                out.addfile(info, io.BytesIO(content))
    if names:
        raise ValueError(f"missing MPICH files {sorted(names)}")
    return data.getvalue()


def launch(digests, args):
    script = "set -eu\n"
    for name, digest in digests.items():
        script += f"cat {name}.part* | xz -dc > {name}\n"
        script += f"echo '{digest}  {name}' | sha256sum -c -\n"
    script += """chmod +x solver
export RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 RUST_TEST_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
(date -u; uname -m; nproc; cat /sys/fs/cgroup/cpu.max /sys/fs/cgroup/memory.max 2>/dev/null || true; sha256sum """
    script += " ".join(digests) + ") > receipt\nrc=0\n"
    script += shlex.join(args) + " > progress 2>&1 || rc=$?\n"
    return script + """date -u >> receipt
echo "status $rc" >>receipt
sha256sum progress >>receipt
tail -3 progress
exit "$rc"
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("solver", type=Path, help="Linux unit-test or live MPI binary")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--mpich", type=Path, help="MPICH root for the five live cases")
    args = parser.parse_args()
    jobs = json.loads((HERE / "evidence.json").read_text())["runs"]
    settings = (PROJECT / "scripts/reana_cases.py").read_text()
    image = re.search("IMAGE = '([^']+)'", settings).group(1)
    parts = {"solver": args.solver.read_bytes()}
    if args.mpich:
        parts["mpi.tar"] = runtime(args.mpich)
    hashes = {k: hashlib.sha256(v).hexdigest() for k, v in parts.items()}
    files = {}
    for key, blob in parts.items():
        packed = lzma.compress(blob, preset=2)
        for i, index in enumerate(range(0, len(packed), 3400000)):
            files[f"{key}.part{i:03d}"] = packed[index:index+3400000]
    for key, job in jobs.items():
        if job["inputs"].keys() != parts.keys():
            continue
        if not image.endswith("@sha256:" + job["image_sha256"]):
            raise ValueError("the REANA image changed")
        run = launch(hashes, job["args"]).encode()
        digest = hashlib.sha256(run).hexdigest()
        if job["inputs"] == hashes and digest != job["command_sha256"]:
            raise ValueError(f"unexpected script change for {key}")
        dest = args.destination / key
        dest.mkdir(parents=True, exist_ok=False)
        for filename, blob in files.items():
            (dest / filename).write_bytes(blob)
        (dest / "execute.sh").write_bytes(run)
        step = dict(name="control", environment=image, compute_backend="kubernetes",
                    kubernetes_memory_limit=job["memory"], kubernetes_cpu_request=str(job["cpu"]),
                    kubernetes_cpu_limit=str(job["cpu"]), commands=["bash execute.sh"])
        spec = dict(version="0.9.0", inputs={"files": [*files, "execute.sh"]},
                    workflow={"type": "serial", "specification": {"steps": [step]}},
                    outputs={"files": ["progress", "receipt"]})
        (dest / "reana.yaml").write_text(json.dumps(spec))
        print(dest, digest, "original inputs" if job["inputs"] == hashes else "rebuilt inputs")


if __name__ == "__main__":
    main()
