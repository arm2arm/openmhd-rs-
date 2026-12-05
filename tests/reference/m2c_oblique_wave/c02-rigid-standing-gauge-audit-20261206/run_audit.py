"""Replay the three original frames and change one word in each negative control."""
import gzip
import io
import json
from pathlib import Path
import struct
import time

from review_gauge_offset import audit
from evolution_inputs import require


origin = json.loads(Path("original-verification.json").read_bytes())
require(origin["passed"] is True, "the archived full-period boost comparisons")
reports = {}
started = time.monotonic()
for frame in ("base", "boost-1", "boost-2"):
    stage = Path("native") / frame
    receipt = json.loads((stage / "outputs/result.json").read_bytes())
    with gzip.open(stage / "native.gz", "rb") as stream:
        result = audit(stream, receipt)
    require(result["passed"] and receipt["case"]["n"] == 8 and receipt["case"]["motion"] == "rigid",
            "the three actual rigid standing frames")
    reports[frame] = result

seed = Path("native/boost-2")
receipt = json.loads((seed / "outputs/result.json").read_bytes())
original_lines = gzip.decompress((seed / "native.gz").read_bytes()).splitlines(keepends=True)
index = next(i for i, line in enumerate(original_lines) if line.startswith(b"STAGE 1 predictor "))
for offset, expected in ((29, "incorrect constant gauge update at step 1"),
                         (23, "periodic mean field out of tolerance at step 1")):
    lines = original_lines.copy()
    fields = lines[index].split()
    before = struct.unpack(">d", bytes.fromhex(fields[offset].decode()))[0]
    fields[offset] = struct.pack(">d", before + 0.001).hex().encode()
    lines[index] = b" ".join(fields) + bytes((10,))
    try:
        audit(io.BytesIO(b"".join(lines)), receipt)
    except ValueError as exc:
        require(str(exc) == expected, "the changed scientific value should fail before trace hash closure")
    else:
        raise ValueError("the corrupted stage was accepted")
print(json.dumps(dict(reports=reports, controls=dict(rejected_offset=True, rejected_mean=True),
                      seconds=time.monotonic()-started, whole_M2c=False),
                 indent=2,sort_keys=True,allow_nan=False))
