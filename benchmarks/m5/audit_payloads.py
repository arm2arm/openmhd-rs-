"""Inspect a trusted, freshly extracted M5 export, including nested run receipts.

Only use on the known source tree. No inner members are extracted or run.
The scan recognizes the compression and split-part formats used in this tree.
"""

import argparse
from collections import Counter
import gzip
from io import BytesIO
import lzma
from pathlib import Path
import re
import tarfile
import zipfile


def scan(name, stream, counts, depth=0):
    if depth > 12:
        raise ValueError(f"unreviewed nesting at {name}")
    header = stream.read(512)
    counts["streams"] += 1
    if header.startswith((b"\x7fELF", b"MZ", b"\xcf\xfa\xed\xfe", b"\xfe\xed\xfa\xcf",
                          b"!<arch>", b"\x00asm")) or re.search(
            r"\.(?:whl|so|a|o|dll|dylib|exe|crate)$", name, re.I):
        raise ValueError(f"native executable or package at {name}")
    if header.startswith((b"\x1f\x8b", b"\xfd7zXZ\x00")):
        counts["compressed"] += 1
        opener = gzip.open if header.startswith(b"\x1f\x8b") else lzma.open
        with opener(BytesIO(header + stream.read()), "rb") as child:
            scan(name + "!", child, counts, depth + 1)
    elif header.startswith(b"PK\x03\x04"):
        counts["zip"] += 1
        with zipfile.ZipFile(BytesIO(header + stream.read())) as archive:
            for member in archive.infolist():
                with archive.open(member) as child:
                    scan(name + "/" + member.filename, child, counts, depth + 1)
    elif header[257:262] == b"ustar":
        counts["tar"] += 1
        with tarfile.open(fileobj=BytesIO(header + stream.read()), mode="r|") as archive:
            for member in archive:
                if member.isfile():
                    with archive.extractfile(member) as child:
                        scan(name + "/" + member.name, child, counts, depth + 1)


def audit(root):
    counts = Counter()
    parts = {}
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"unexpected link {path}")
        if not path.is_file():
            continue
        counts["files"] += 1
        if re.search(r"\.part[0-9]+$", path.name):
            parts.setdefault(path.with_suffix(""), []).append(path)
        else:
            with path.open("rb") as stream:
                scan(str(path), stream, counts)
    for name, group in parts.items():
        if [int(p.suffix[5:]) for p in group] != list(range(len(group))):
            raise ValueError(f"missing part of {name}")
        scan(str(name), BytesIO(b"".join(p.read_bytes() for p in group)), counts)
    if not counts["files"]:
        raise ValueError("empty export")
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    print(dict(audit(parser.parse_args().export)))
