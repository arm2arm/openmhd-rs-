"""Descriptive cell differences from the verified coupled archives."""
from hashlib import sha256
import json
import lzma
from pathlib import Path
import struct
import sys


def load(root, n, rule, trial):
    data = (root / f"{rule}{n}" / "coupled.bin.xz").read_bytes()
    if sha256(data).hexdigest() != trial["archive"]:
        raise ValueError("archive digest")
    raw = lzma.decompress(data)
    header = f"PAIRED_TUBE_1 {n}\n".encode()
    width = 8+208*2*n**3
    if not raw.startswith(header) or len(raw) != len(header)+width*(len(trial["frames"])+1):
        raise ValueError("frame count")
    for j, frame in enumerate(trial["frames"], 1):
        i = len(header)+j*width
        row = raw[i:i+width]
        if sha256(row).hexdigest() != frame["digest"]:
            raise ValueError("frame digest")
        yield frame["step"], struct.iter_unpack("<6d160x", row[8:])


def differences(root, report):
    comparisons = []
    for key, grid in report["grids"].items():
        n = int(key)
        local, rim = (load(root, n, r, grid["trials"][r]) for r in ("local", "rim"))
        for (i, a), (j, b) in zip(local, rim):
            if i != j:
                raise ValueError("different clocks")
            largest = [0.]*6
            count = 0
            for x, y in zip(a, b):
                count += int(x[:5] != y[:5])
                for k, (v, w) in enumerate(zip(x, y)):
                    largest[k] = max(largest[k], abs(v-w))
            comparisons.append(dict(n=n, step=i, changed_cells=count,
                                    conserved_density=[v*n**3 for v in largest[:5]],
                                    pressure=largest[5]))
    return comparisons


if __name__ == "__main__":
    report = json.loads(Path(__file__).with_name("report.json").read_bytes())
    print(json.dumps(differences(Path(sys.argv[1]), report), indent=2, allow_nan=False))
