"""Generate DXID0001 for the two attested step-zero native inputs only."""
from hashlib import sha256
import struct
import numpy as np

from cosmic_groups import require
from lineage import native, tracked
from measure import ORIGINS

SOURCE = "8f1bc4620e021f018f9a124f27c72e29994acbc7"
BUILD = "9e5621b117b50126f1d0d7a432c141b08b2c96b31b89fe6c235ea2e9edb4536f"


def origin(raw, side):
    return at_zero(raw, side**3, ORIGINS[side])


def at_zero(raw, count, digest):
    _, dm = native(raw, count, True)
    key = sha256(raw).digest()
    require(key.hex() == digest, "wrong initial state")
    block = (struct.pack("<8sQ", b"DXID0001", count) + key + key
             + np.arange(count+1, 2*count+1, dtype="<u4").tobytes())
    companion = block + sha256(block).digest()
    _, loaded, indices = tracked(raw, raw, companion, count)
    require(np.array_equal(dm, loaded) and np.array_equal(indices, np.arange(count)),
            "initial identity")
    return companion


if __name__ == "__main__":
    import gzip
    from pathlib import Path
    initial = gzip.decompress(Path("a-0.0156.bin.gz").read_bytes())
    proof = at_zero(initial, 16**3, sha256(initial).hexdigest())
    require(proof == gzip.decompress(Path("a-0.0156.bin.ids.gz").read_bytes()),
            "native ID bytes")
    for offset, value in [(0, .016), (8, 63.), (16, 1.)]:
        bad = initial[:offset]+struct.pack("<d", value)+initial[offset+8:]
        try:
            at_zero(bad, 16**3, sha256(bad).hexdigest())
        except ValueError as exc:
            require(str(exc) == "native opening", "wrong refusal")
        else:
            raise ValueError("nonzero epoch accepted")
    try:
        at_zero(initial, 16**3, "0"*64)
    except ValueError as exc:
        require(str(exc) == "wrong initial state", "wrong digest refusal")
    else:
        raise ValueError("unrecognized initial file accepted")
    print("Matched archived native companion for 4096 IDs. Four refusals passed.",
          sha256(proof).hexdigest())
