"""Compare sealed moving checkpoints from two independently built executables.

For read-only analysis only. Neither reader nor checkpoint bytes are modified.
The fixed fixtures use the topological or mesh-scaled parent formats below.
"""
import hashlib
import math
from pathlib import Path
import struct
import sys


def require(ok, why):
    if not ok:
        raise ValueError(why)


def word(raw, offset):
    return struct.unpack_from("<Q", raw, offset)[0]


def envelope(raw):
    require(len(raw) >= 64 and raw[:16] == b"OPENMHD-RESTART\0", "magic")
    require(word(raw, 24) == len(raw)-64, "length")
    require(hashlib.sha256(raw[:-32]).digest() == raw[-32:], "checksum")
    return word(raw, 16)


def survey(raw, binary):
    require(envelope(raw) == 0x4D344D5600000001, "moving version")
    end = 40+word(raw, 32)
    require(end < len(raw)-32, "parent range")
    parent = raw[40:end]
    version = envelope(parent)
    start = {0x4D32433300000001: 32, 0x4D3243330000000B: 56}.get(version)
    require(start is not None, "unsupported method")
    require(len(parent) >= start+80+32 and word(parent, start) == 32
            and word(parent, start+40) == 32, "fingerprint lengths")
    require(parent[start+48:start+80].hex() == binary, "executable digest")
    # Compare every original byte except the two digests of the build
    # and the SHA-256 seals which depend on them, checked separately above.
    return (raw[:40], parent[:start+8], parent[start+40:start+48],
            parent[start+80:-32], raw[end:-32])


def compare(a, b, first_binary, second_binary):
    old = survey(a, first_binary)
    new = survey(b, second_binary)
    require(old == new, "different method, state, ledger or witness")
    return sum(map(len, old))


def histories(old, new):
    """Match scientific fields, per-rank work and deliveries across builds."""
    require(old["case"] == new["case"], "case changed")
    require(old.get("received") == new.get("received") and old.get("rows") == new.get("rows"),
            "communication changed")
    for a, b in zip(old["ranks"], new["ranks"], strict=True):
        # The last column alone is a digest of a build-specific native file.
        def trace(rank):
            return [s.split()[:-1] if s.startswith("TICK ") else s.split() for s in rank["trace"]]
        require(trace(a) == trace(b), "physical history changed")

        def diagnostics(rank):
            out = []
            for line in rank["diagnostics"]:
                parts = line.split()
                if parts[0] == "COST":
                    out.append(parts[:2]+parts[4:])  # exclude elapsed time and high-water mark
                elif parts[0] in ("PHASE", "WINDOW"):
                    # The MPI driver emits five and three wall times respectively.
                    first_time = 7 if parts[0] == "PHASE" else 9
                    require(len(parts) == 12 and all(0 <= float(v) < math.inf
                            for v in parts[first_time:]), "per-rank timing")
                    out.append(parts[:first_time])
                else:
                    out.append(parts)
            return out
        require(diagnostics(a) == diagnostics(b), "divergence, work or exchanges changed")


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit("usage: compare_checkpoints.py FILE_A FILE_B EXE_SHA256_A EXE_SHA256_B")
    a, b = [Path(p).read_bytes() for p in sys.argv[1:3]]
    print(compare(a, b, *sys.argv[3:]), "matching bytes after separate integrity checks")
