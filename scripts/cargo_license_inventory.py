"""List declared licenses in the four active Cargo builds. Requires Python 3.11+."""

import csv
import hashlib
import os
from pathlib import Path
import sys
import tarfile
import tomllib

ROOT = Path(__file__).resolve().parents[1]
LOCKFILES = {
    "workspace": "Cargo.lock",
    "mpi": "apps/openmhd-mpi/Cargo.lock",
    "mesh-benchmark": "benchmarks/m2/backend/Cargo.lock",
    "gravity-benchmark": "benchmarks/m3/gravity-threading/Cargo.lock",
}
REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"


def locked_packages():
    packages = {}
    for scope, filename in LOCKFILES.items():
        lock = tomllib.loads((ROOT / filename).read_text(encoding="utf-8"))
        for package in lock["package"]:
            if "source" not in package:
                continue  # First-party path package.
            if package["source"] != REGISTRY:
                raise ValueError(f"Review external source in {filename}: {package['source']}")
            key = package["name"], package["version"]
            checksum, scopes = packages.setdefault(key, (package["checksum"], []))
            if checksum != package["checksum"]:
                raise ValueError(f"Conflicting checksums for {key}")
            scopes.append(scope)
    return packages


def registry_license(cache, name, version, checksum):
    stem = f"{name}-{version}"
    for archive in sorted(cache.glob(f"*/{stem}.crate")):
        with archive.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != checksum:
                continue
            stream.seek(0)
            with tarfile.open(fileobj=stream, mode="r:gz") as crate:
                manifest = tomllib.loads(crate.extractfile(f"{stem}/Cargo.toml").read().decode())
            package = manifest["package"]
            if (package["name"], package["version"]) != (name, version):
                raise ValueError(f"Manifest identity differs from lockfile for {stem}")
            return package["license"]
    raise ValueError(f"Missing checksum-matched archive for {stem}. Run cargo fetch --locked for its manifest.")


def main():
    cargo_home = Path(os.environ.get("CARGO_HOME", Path.home() / ".cargo"))
    cache = cargo_home / "registry" / "cache"
    rows = []
    for (name, version), (checksum, scopes) in sorted(locked_packages().items()):
        license_expression = registry_license(cache, name, version, checksum)
        rows.append((name, version, license_expression, ",".join(scopes), checksum))
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("crate", "version", "declared_license", "lockfiles", "crate_sha256"))
    writer.writerows(rows)


if __name__ == "__main__":
    main()
