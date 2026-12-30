"""Audit REANA run/restart.bin files without resuming them."""

import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sheet import read  # noqa: E402

HERE = Path(__file__).resolve().parent


def check(path, data):
    raw = path.read_bytes()
    # The driver appends four words AFTER the sealed shearing-box state.
    magic, version, n = struct.unpack_from("<16sQQ", raw)
    if (magic != b"OPENMHD-RESTART\0" or version != 0x5348454152000005
            or n+96 != len(raw) or hashlib.sha256(raw[:-64]).digest() != raw[-64:-32]):
        raise ValueError(f"{path}: envelope mismatch")
    src_len = struct.unpack_from("<Q", raw, 32)[0]
    offset = 40+src_len
    length, binary = struct.unpack_from("<Q32s", raw, offset)
    cells = struct.unpack_from("<3Q", raw, offset+40)
    gamma = struct.unpack_from("<d", raw, offset+40+8*8)[0]
    t = struct.unpack_from("<d", raw, offset+40+18*8)[0]
    steps, halved, dt, held = struct.unpack("<QQdQ", raw[-32:])
    expected = 2 if data["args"][3] == "2" else 5/3
    text = data["log"].strip()
    stopped = re.fullmatch(r"STOPPED at t = ([0-9.e+-]+) after (\d+) steps", text)
    complete = re.fullmatch(r"COMPLETE t = ([0-9.e+-]+) in (\d+) steps, (\d+) trials halved, \d+ s", text)
    status = stopped or complete
    last = read(data["history"].encode(), True)[-1]
    same = t == last["t"]
    if (length != 32 or binary.hex() != data["binary"] or cells != (512, 512, 1)
            or gamma != expected or not (0 < t <= float(data["args"][7]))
            or not math.isfinite(dt) or not 0 < dt <= 1/64 or held > 31
            or not last["t"] <= t < last["t"]+0.25
            or (same and (steps, halved) != (last["steps"], last["halved"]))
            or (not same and (steps <= last["steps"] or halved < last["halved"]))
            or halved-last["halved"] > 13*(steps-last["steps"])
            or not status or float(status[1]) != t or int(status[2]) != steps
            or (complete and (t != float(data["args"][7]) or int(complete[3]) != halved))):
        raise ValueError(f"{path}: inconsistent terminal checkpoint at {t} with {steps} steps")
    return dict(sha256=hashlib.sha256(raw).hexdigest(), time=t, steps=steps, halved=halved,
                next_step=dt, held=held, trailer=raw[-32:].hex(), binary=binary.hex())


if __name__ == "__main__":
    result = {}
    for mode in ("conditional", "unconditional"):
        for gas in ("2", "53"):
            key = mode+gas
            capture = json.loads((HERE/"logs"/(key+".txt")).read_bytes())
            result[key] = check(Path(sys.argv[1])/key/"run"/"restart.bin", capture)
    print(json.dumps(result, indent=2, allow_nan=False, sort_keys=True))
