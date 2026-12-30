"""Locate the measured axial contrast on stored Interface cells."""
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import re
import struct
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent / "reversal"))
from frames import BANDS, radii
from observe import interface, require, unpack


def parts(vectors, groups, b2):
    count = len(vectors)
    require(count and sorted(i for g in groups for i in g) == list(range(count)), "partition")
    denom = count*math.sqrt(5*b2)
    return [math.fsum(abs(2*vectors[i][2]-vectors[i][0]) for i in ids)/denom for ids in groups]


def measured(data, log, n):
    digest, = re.findall(r"^([0-9a-f]{64})  history.bin.xz$", log, re.M)
    line, = re.findall(r"^SCAN (.*)$", log, re.M)
    saved = json.loads(line)
    require(sha256(data).hexdigest() == digest and saved["rule"] == "interface" and
            saved["n"] == n and saved["mode"] == "track", "wrong archive")
    rows = []
    for pos, (step, row) in enumerate(unpack(lzma.decompress(data), n, "track")):
        frame = saved["rows"][pos]
        require(step == frame["step"] and sha256(row).hexdigest() == frame["frame"], "digest")
        tick = step//(n//16)
        fields = list(struct.iter_unpack("<80x3d104x", row[8:]))
        if not tick:
            b2 = math.fsum(math.hypot(*v)**2 for v in fields)/len(fields)
            require(b2 == saved["b2"], "seed")
        if tick not in (32, 48, 64):
            continue
        bins = radii(n, tick)
        values = parts(fields, bins, b2)
        err = math.fsum(values)-frame["axial"]
        require(abs(err) <= 1e-10, "axial")
        item = dict(tick=tick, cells=list(map(len, bins)), axial=values, error=err)
        if tick != 64:
            marks = interface(n, fields)
            item["marks"] = [sum(marks[i] for i in ids) for ids in bins]
            require(sha256(marks).hexdigest() == frame["mask"]["marks"] and
                    sum(item["marks"]) == frame["mask"]["marked"], "mark mismatch")
        rows.append(item)
    return dict(n=n, archive=digest, bands=BANDS, rows=rows)


if __name__ == "__main__":
    result = measured(Path("history.bin.xz").read_bytes(), Path("measured").read_text(),
                      int(sys.argv[1]))
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
