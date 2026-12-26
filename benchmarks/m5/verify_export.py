"""Audit an unprefixed Git tar stream against a specified commit and reviewed notices."""

import argparse
from hashlib import sha1, sha256
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
# These are original immutable run receipts with 15 embedded Linux executables.
OMIT = {
    "docs/galaxy/results/dynamic_tessellation3/measurements.tar.gz",
    "docs/galaxy/results/m2a_general_20261125/predicate-budget-build.tar.gz",
    "docs/galaxy/results/m2b_closure/prerequisites.tar.gz",
    "docs/galaxy/results/m2c_centroid/measurements.tar.gz",
    "docs/galaxy/results/m2c_moving/face-motion-detailed.tar.gz",
    "docs/galaxy/results/m2c_moving/face-motion-initial.tar.gz",
    "docs/galaxy/results/m2c_moving/point-cdot.tar.gz",
    "docs/galaxy/results/m2c_moving/shared-face/build-map.tar.gz",
    "tests/reference/m3_indexed_geometry/indexed-periodic-geometry.tar.gz",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def inventory(commit):
    entries = {}
    for entry in git("ls-tree", "-r", "-z", commit).decode().rstrip("\0").split("\0"):
        meta, name = entry.split("\t", 1)
        mode, kind, oid = meta.split()
        if kind != "blob" or mode not in ("100644", "100755"):
            raise ValueError(f"unreviewed Git entry {name}")
        entries[name] = (mode == "100755", oid)
    for name in OMIT:
        del entries[name]
    return entries


def verify(stream, expected, pins):
    pending = expected.copy()
    manifest = sha256()
    total = 0
    if not pins or pins.keys() - pending.keys():
        raise ValueError("missing notice inventory or pinned file")
    with tarfile.open(fileobj=stream, mode="r|") as archive:
        for file in archive:
            name = file.name
            if file.isdir():
                if name.startswith("/") or ".." in name.split("/"):
                    raise ValueError("invalid directory")
                continue
            if not file.isfile() or name not in pending:
                raise ValueError(f"unexpected, non-regular or duplicated entry {name}")
            executable, oid = pending.pop(name)
            if bool(file.mode & 0o111) != executable or file.mode & 0o7000:
                raise ValueError(f"unexpected mode for {name}")
            obj = sha1(f"blob {file.size}\0".encode())
            digest = sha256()
            with archive.extractfile(file) as data:
                for block in iter(lambda: data.read(1024 * 1024), b""):
                    obj.update(block)
                    digest.update(block)
            if obj.hexdigest() != oid:
                raise ValueError(f"differs from Git at {name}")
            if name in pins and pins[name] != digest.hexdigest():
                raise ValueError(f"unreviewed release material {name}")
            manifest.update(f"{int(executable)} {digest.hexdigest()}  {name}\n".encode())
            total += file.size
    if pending:
        raise ValueError(f"missing {len(pending)} files including {min(pending)}")
    return dict(files=len(expected), bytes=total, pins=len(pins), manifest_sha256=manifest.hexdigest())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    args = parser.parse_args()
    commit = git("rev-parse", "--verify", args.revision + "^{commit}").decode().strip()
    pins = {}
    for line in (HERE / "notices.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        if name in pins:
            raise ValueError("duplicate notice pin")
        pins[name] = digest
    result = verify(sys.stdin.buffer, inventory(commit), pins)
    print("commit", commit)
    print("tree", git("rev-parse", commit + "^{tree}").decode().strip())
    for key, value in result.items():
        print(key, value)


if __name__ == "__main__":
    main()
