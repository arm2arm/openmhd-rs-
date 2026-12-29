#!/usr/bin/env python3
"""Download the large raw outputs that are kept outside Git.

usage: raw_outputs.py fetch [PATH...]   download, verify and unpack
       raw_outputs.py check [PATH...]   verify the files that are present

PATH is a file or folder relative to the repository root. Without one, all
outputs are selected. raw-outputs.json lists every file with its SHA-256.
"""

import hashlib
import json
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
MANIFEST = HERE / "raw-outputs.json"


def digest(stream):
    value = hashlib.sha256()
    while block := stream.read(1 << 20):
        value.update(block)
    return value.hexdigest()


def matches(path, row):
    if not path.is_file() or path.stat().st_size != row["bytes"]:
        return False
    with path.open("rb") as stream:
        return digest(stream) == row["sha256"]


def select(files, wanted):
    names = [name.strip("/") for name in wanted]
    chosen = {p: r for p, r in files.items()
              if not names or any(p == n or p.startswith(n + "/") for n in names)}
    if not chosen:
        raise SystemExit("no raw output matches " + " ".join(wanted))
    return chosen


def fetch(manifest, chosen, base):
    todo = {p: r for p, r in chosen.items() if not (ROOT / p).exists()}
    for path in chosen.keys() - todo.keys():
        if not matches(ROOT / path, chosen[path]):
            raise SystemExit(f"{path} exists with other content and was left alone")
    for name in sorted({row["archive"] for row in todo.values()}):
        archive = manifest["archives"][name]
        print(f"{name}: {archive['bytes'] / 1e6:.1f} MB", flush=True)
        with tempfile.TemporaryFile() as store:
            with urllib.request.urlopen(f"{base}/{name}") as source:
                while block := source.read(1 << 20):
                    store.write(block)
            store.seek(0)
            if digest(store) != archive["sha256"]:
                raise SystemExit(f"{name}: wrong SHA-256, nothing unpacked")
            store.seek(0)
            with tarfile.open(fileobj=store) as members:
                for path, row in todo.items():
                    if row["archive"] != name:
                        continue
                    data = members.extractfile(path).read()
                    if hashlib.sha256(data).hexdigest() != row["sha256"]:
                        raise SystemExit(f"{path}: wrong SHA-256")
                    target = ROOT / path
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(data)
    print(f"{len(todo)} files unpacked, {len(chosen) - len(todo)} already present")


def check(chosen):
    present = {p: r for p, r in chosen.items() if (ROOT / p).exists()}
    wrong = [p for p, r in present.items() if not matches(ROOT / p, r)]
    print(f"{len(present)} of {len(chosen)} files present, {len(wrong)} wrong")
    for path in wrong:
        print("WRONG", path)
    return bool(wrong)


def main(args):
    if not args or args[0] not in ("fetch", "check"):
        raise SystemExit(__doc__)
    manifest = json.loads(MANIFEST.read_text())
    chosen = select(manifest["files"], args[1:])
    if args[0] == "check":
        return check(chosen)
    fetch(manifest, chosen, manifest["release"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
