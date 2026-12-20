"""Check semantic restart validation on a genuine, same-binary pilot."""
from hashlib import sha256
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

from live_checkpoint import Reader
from verify_owners import require


def rejected(binary, data, mode, reason):
    # Request a stop equal to the saved epoch. A wrongly accepted image would
    # then fail with "empty density segment", which must not satisfy this test.
    with tempfile.TemporaryDirectory() as tmp:
        source, dest = Path(tmp)/"source", Path(tmp)/"output"
        source.write_bytes(data)
        run = subprocess.run([binary, "serial", source, f"owner-density-{mode}-one", dest],
                             capture_output=True, timeout=30)
        require(run.returncode > 0 and reason.encode() in run.stderr and not run.stdout
                and not dest.exists() and source.read_bytes() == data, f"expected {reason}")


def check(binary, path):
    raw = path.read_bytes()
    mode = "live8-mixed"
    outer = Reader(raw, 1)
    require(outer.section() == b"quarter-volume-cic-v1"
            and outer.take("QdB") == (8, 1., 1), "8³ transported pilot")
    outer.section()
    anchor = outer.at+8+512*8
    for other in ("quarter-mixed", "live4-mixed", "live16-mixed"):
        rejected(binary, raw, other, "wrong gravity assignment or PM grid")
    rejected(binary, raw, "live8-fine", "wrong gravity control")
    rejected(binary, raw, "mixed", "wrong gravity control")
    rejected(binary, raw, mode, "empty density segment")
    for pos, fmt, value, reason in [
        (outer.at, "Q", 1, "invalid gravity fit epoch"),
        (outer.at+8, "d", 0., "PM remap factors"),
        (outer.at+8, "d", float("nan"), "PM remap factors"),
        (anchor, "Q", 1024, "wrong PM anchor owner"),
        (anchor+16, "d", float("nan"), "transport origin"),
    ]:
        bad = bytearray(raw)
        struct.pack_into("<"+fmt, bad, pos, value)
        rejected(binary, bad, mode, "restart SHA-256 mismatch")
        bad[-32:] = sha256(bad[:-32]).digest()
        rejected(binary, bad, mode, reason)
    print("Valid epoch control, five mismatched modes and ten damaged images checked")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]))
