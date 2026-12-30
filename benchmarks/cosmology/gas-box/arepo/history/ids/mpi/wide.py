"""Manufacture WIDE.md's fixed-volume gas-site offset on REANA only."""
from hashlib import sha256
from pathlib import Path
import struct

import numpy as np


def require(ok):
    if not ok:
        raise ValueError("unexpected step-63 fixture")


def save(name, value):
    with Path("wide-" + name).open("xb") as file:
        file.write(value)
    print(sha256(value).hexdigest(), "wide-" + name)


n, h = 16**3, 50/16
original = Path("a-0.0156.bin").read_bytes()
for name, step in [("a-0.0156.bin", 0), ("restart.bin", 63)]:
    raw = Path(name).read_bytes()
    require(raw[:8] == original[:8] and raw[16:] == original[16:])
    require(struct.unpack("<6d", raw[:48]) == (1/64, step, 0, 0, n, n))
    require(len(raw) == 8*(6+23*n))
    side = Path(name + ".ids").read_bytes()
    require(side[:16] == struct.pack("<8sQ", b"DXID0001", n))
    require(side[16:80] == sha256(original).digest() + sha256(raw).digest())
    require(side[80:-32] == np.arange(n+1, 2*n+1, dtype="<u4").tobytes())
    require(side[-32:] == sha256(side[:-32]).digest())

    data = np.frombuffer(raw, "<f8").copy()
    gas = data[6:6+16*n].reshape(n, 16)
    i = np.arange(n)
    expected = (np.column_stack((i % 16, i//16 % 16, i//256)) + 0.25) * h
    require(np.array_equal(gas[:, :3], expected))
    require(np.array_equal(gas[:, 12:15], expected) and (gas[:, 15] == h**3).all())
    gas[:, 0] += np.where(i % 2, -1, 1) * (5*h/16)
    offsets = (gas[:, 0] - expected[:, 0]).reshape(256, 16)
    require((offsets + np.roll(offsets, -1, axis=1) == 0).all())
    new = data.tobytes()
    require(new[-56*n:] == raw[-56*n:])
    if step == 0:
        origin = sha256(new).digest()
        first = new
    else:
        require(new[:8] == first[:8] and new[16:] == first[16:])
    body = side[:16] + origin + sha256(new).digest() + side[80:-32]
    save(name, new)
    save(name + ".ids", body + sha256(body).digest())
