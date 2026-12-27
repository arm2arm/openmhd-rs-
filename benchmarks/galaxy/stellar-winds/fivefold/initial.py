#!/usr/bin/env python3
"""Compare the common physical state of the two sealed initial restarts."""
from hashlib import sha256
from pathlib import Path
import struct
import sys


def physical(path, magic):
    raw = path.read_bytes()
    if raw[:8] != magic or sha256(raw[:-32]).digest() != raw[-32:]:
        raise ValueError(f"{path}: wrong version or checksum")
    gas, = struct.unpack_from("<Q", raw, 41 * 8)
    offset = (42 + 13 * gas) * 8
    particles, = struct.unpack_from("<Q", raw, offset)
    end = offset + (1 + 11 * particles) * 8
    if particles != 1_275_000 or end > len(raw) - 32:
        raise ValueError(f"{path}: unexpected particle block")
    if magic == b"galaxy06" and end != len(raw) - 32:
        raise ValueError("unexpected thermal extension")
    # Skip only the version word, the wind extension and the file checksum.
    return raw[8:end]


def common(runs):
    a = physical(runs / "thermal/snapshots/0000.bin", b"galaxy06")
    b = physical(runs / "kinetic/snapshots/0000.bin", b"galaxy07")
    if a != b:
        raise ValueError("the initial physical states differ")
    return sha256(a).hexdigest()


if __name__ == "__main__":
    print(common(Path(sys.argv[1])))
