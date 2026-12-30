#!/usr/bin/env python3
"""Stage small, uncompressed inputs for a REANA build. Never runs Cargo locally."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
PART = 2_500_000
DRIVERS = ("reana/compile_linux.py", "reana/remote.py", "reana/locked_dependencies.py",
           "reana/m3/mpi_runtime.py")
SOURCES = ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "apps", "crates",
           "docs/galaxy/fixtures/geometry3_analytic_v1.json",
           *("benchmarks/g3/one-zone/reference/" + name + ".csv"
             for name in ("coefficients", "events", "histories", "ionization", "microwave")),
           *("benchmarks/galaxy/bounded-mhd/wall-face/" + name + ".json"
             for name in ("cases", "input", "oracle")))


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def dependencies(lock):
    """Only original registry files that match a checksum from the selected lock."""
    home = Path(os.environ.get("CARGO_HOME", Path.home()/".cargo"))
    caches = sorted((home/"registry/cache").glob("index.crates.io-*"))
    target = io.BytesIO()
    with tarfile.open(fileobj=target, mode="w") as archive:
        for dep in tomllib.loads(lock.decode())["package"]:
            if "source" not in dep:
                continue
            name = dep["name"] + "-" + dep["version"] + ".crate"
            if (dep["source"] != "registry+https://github.com/rust-lang/crates.io-index"
                    or not re.fullmatch(r"[a-zA-Z0-9._+-]+", name)):
                raise ValueError("Unsupported dependency " + name)
            for cache in caches:
                path = cache/name
                if path.is_file() and not path.is_symlink():
                    raw = path.read_bytes()
                    if sha(raw) == dep["checksum"]:
                        info = tarfile.TarInfo(name)
                        info.size = len(raw)
                        archive.addfile(info, io.BytesIO(raw))
                        break
            else:
                raise ValueError("Missing authenticated registry archive " + name)
    return target.getvalue()


def prepare(dest, mpi, example, package):
    if mpi and package:
        raise ValueError("The MPI manifest already selects openmhd-mpi")
    if not mpi and bool(example) != bool(package):
        raise ValueError("Choose both --package and --example, or neither")
    for value in (example, package):
        if value is not None and not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_-]*", value):
            raise ValueError("Invalid Cargo target name")
    revision = git("rev-parse", "HEAD").decode().strip()
    if git("status", "--porcelain", "--untracked-files=normal", "--", *SOURCES, *DRIVERS):
        raise ValueError("Commit build inputs before staging a new workflow")
    drivers = {Path(p).name: git("show", revision+":"+p) for p in DRIVERS}
    image = re.search(r"^IMAGE = '([^']+@sha256:[a-f0-9]{64})'$",
                      drivers["remote.py"].decode(), re.M)[1]
    lock = "apps/openmhd-mpi/Cargo.lock" if mpi else "Cargo.lock"
    archives = {"source.tar": git("archive", "--format=tar", revision, "--", *SOURCES),
                "registry.tar": dependencies(git("show", revision+":"+lock))}
    plan = dict(source_revision=revision, mpi=mpi, example=example, package=package,
                cpu=4, memory="16Gi", image=image, archives={},
                drivers={k: sha(v) for k, v in drivers.items()})
    dest.mkdir(parents=True, exist_ok=False)
    files = []
    for name, data in archives.items():
        parts = []
        for i in range(0, len(data), PART):
            part = f"{name}.part{i//PART:03d}"
            (dest/part).write_bytes(data[i:i+PART])
            parts.append(part)
        plan["archives"][name] = dict(sha256=sha(data), parts=parts)
        files.extend(parts)
    drivers["build-input.json"] = (json.dumps(plan, indent=2, sort_keys=True)+"\n").encode()
    for name, data in drivers.items():
        (dest/name).write_bytes(data)
        files.append(name)
    checksum = sha(drivers["build-input.json"])
    step = dict(name="compile", environment=image, compute_backend="kubernetes",
                kubernetes_cpu_request=str(plan["cpu"]), kubernetes_cpu_limit=str(plan["cpu"]),
                kubernetes_memory_limit=plan["memory"],
                commands=[f"timeout 3600 python3 -Bu compile_linux.py {checksum}"])
    outputs = ["build.json"] + (["solver"] if example else [])
    spec = dict(version="0.9.0", inputs=dict(files=files),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (dest/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    print(f"Staged {revision} in {dest}. Input SHA-256 {checksum}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("destination", type=Path)
    cli.add_argument("--mpi", action="store_true", help="Use the standalone Linux MPI manifest")
    cli.add_argument("--example", help="Build one release executable instead of compiling test targets")
    cli.add_argument("--package", help="Root workspace package for --example")
    args = cli.parse_args()
    prepare(args.destination, args.mpi, args.example, args.package)
