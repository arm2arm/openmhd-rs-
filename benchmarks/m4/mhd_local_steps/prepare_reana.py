#!/usr/bin/env python3
"""Prepare the pinned local MHD build and individual REANA case workflows."""

import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "scripts"))
from prepare_general_geometry_jobs import stage
from cases import short_cases, wave_cases

SOURCE = ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "crates", "apps",
          "docs/galaxy/fixtures/geometry3_analytic_v1.json", "reana/remote.py")
PROGRAMS = ("m2c-c03-initial", "m2c-alfven")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(body):
    return (json.dumps(body, indent=2, allow_nan=False) + "\n").encode()


def git(*args, cwd=ROOT, **kwargs):
    return subprocess.check_output(["git", *args], cwd=cwd, **kwargs)


def prepare_build(dest, revision):
    revision = git("rev-parse", revision).decode().strip()
    source = git("archive", "--format=tar.gz", revision, "--", *SOURCE)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        source_file = work / "source.tar.gz"
        source_file.write_bytes(source)
        tree = work / "tree"
        tree.mkdir()
        with tarfile.open(source_file) as archive:
            archive.extractall(tree, filter="data")
        git("init", "--quiet", cwd=tree)
        git("add", ".", cwd=tree)
        git("-c", "user.name=OpenMHD REANA build", "-c", "user.email=build@example.invalid",
            "commit", "--quiet", "--no-gpg-sign", "-m", revision, cwd=tree)
        fixture = git("rev-parse", "HEAD", cwd=tree).decode().strip()
        bundle = work / "source.bundle"
        git("bundle", "create", str(bundle), "HEAD", cwd=tree)
        bootstrap = (tree / "reana/remote.py").read_bytes()
        files = [path for path in sorted(tree.rglob("*"))
                 if path.is_file() and ".git" not in path.relative_to(tree).parts]
        with tarfile.open(source_file, "w:gz") as archive:
            for path in files:
                archive.add(path, arcname=str(path.relative_to(tree)), recursive=False)
        inputs = {"source.tar.gz.part000": source_file.read_bytes(), "source.bundle.part000": bundle.read_bytes(),
                  "remote.py": bootstrap, "reana_build.py": (HERE / "reana_build.py").read_bytes()}
        snapshot = dict(
            revision=fixture, source_revision=revision, compact_history=True,
            upload_sha256={name: sha(body) for name, body in inputs.items()},
            source_sha256={str(path.relative_to(tree)): sha(path.read_bytes())
                           for path in files},
            archives={name: dict(parts=[name + ".part000"], sha256=sha(inputs[name + ".part000"]))
                      for name in ("source.tar.gz", "source.bundle")},
        )
    inputs["snapshot.json"] = encode(snapshot)
    stage(dest, inputs, "reana_build.py", [
        "build.json", "build.log", "runtime.json", *(name + ".gz" for name in PROGRAMS)
    ], 4, "12Gi", 3300, "local-mhd-build")


def prepare_case(dest, build, description, threads):
    report = json.loads((build / "build.json").read_bytes())
    program = description["program"]
    record = report["programs"][program]
    packed = (build / (program + ".gz")).read_bytes()
    if report["passed"] is not True or sha(packed) != record["packed_sha256"]:
        raise ValueError("case requires a verified successful build")
    if sha(gzip.decompress(packed)) != record["sha256"]:
        raise ValueError("invalid native binary digest")
    description.update(source=report["source"], binary=record, threads=threads)
    inputs = {
        "binary.gz": packed, "case.json": encode(description),
        "reana_case.py": (HERE / "reana_case.py").read_bytes(),
    }
    if program == "m2c-alfven":
        sys.path.insert(0, str(ROOT / "benchmarks/m2/alfven"))
        from evolution_inputs import DOMAIN, catalog_rows, velocity_words
        from fixed_mesh import build_catalog
        n, motion = description["n"], description["motion"]
        catalog = DOMAIN + b"".join(prefix + b" " + velocity_words(motion, point) + b" 0\n"
                                    for prefix, point, _ in catalog_rows(build_catalog(n, "regular"), n))
        description["catalog_sha256"] = sha(catalog)
        inputs["catalog.txt"] = catalog
    freeze = "STEP_HALVING_FREEZE.md" if description.get("halving") else "FREEZE.md"
    description["freeze_sha256"] = sha((HERE / freeze).read_bytes())
    inputs["case.json"] = encode(description)
    stage(dest, inputs, "reana_case.py", ["case-results.json", "traces.tar.gz"],
          threads, "8Gi", 1800, "local-mhd-case")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("build", "cases", "halving", "restart-probe"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--revision", default="HEAD")
    parser.add_argument("--build", type=Path)
    parser.add_argument("--threads", type=int, default=4)
    args = parser.parse_args()
    if args.mode == "build":
        prepare_build(args.output.resolve(), args.revision)
    elif args.mode == "restart-probe":
        case = next(c for c in short_cases() if c["name"] == "restart-mixed-vortex-16-rigid-rest")
        case.update(name="restart-rigid-vortex-clock-probe", probe_caps=[64, 56, 48, 42, 36, 32, 28, 24])
        prepare_case(args.output, args.build, case, args.threads)
    else:
        for case in wave_cases(halving=True) if args.mode == "halving" else short_cases():
            prepare_case(args.output / case["name"], args.build, case, args.threads)


if __name__ == "__main__":
    main()
