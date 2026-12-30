"""Read the coupled frames and the original Drift part of the paired archive."""
from hashlib import sha256
import io
import json
import lzma
import math
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "reversal"))
from frames import read, require


def decode(raw, n, original=False):
    sample = read(io.BytesIO(raw), n, carried=True)
    stream = io.BytesIO(raw)
    stream.readline()
    rows = []
    volume = 1/n**3
    for frame in sample["frames"]:
        step = frame["step"]
        clock = stream.read(8)
        row = stream.read(208*2*n**3)
        gas, full, magnet = sha256(clock), sha256(clock), sha256(clock)
        for i in range(0, len(row), 208):
            gas.update(row[i:i+40])
            full.update(row[i:i+128])
            magnet.update(row[i+128:i+208])
            if not original:
                require(row[i+48:i+128] == row[i+128:i+208], "different magnetic copies")
        cells = list(struct.iter_unpack("<26d", row))
        amounts = [math.fsum(q[k] for q in cells) for k in range(5)]
        if not step:
            seed = amounts
            scales = [seed[0]] + [math.sqrt(2*seed[0]*seed[4])]*3 + [seed[4]]
        drift = [(a-b)/s for a, b, s in zip(amounts, seed, scales)]
        require(max(map(abs, drift)) == frame["conservation"], "saved gas budget")
        error = 0.
        for q in cells:
            kinetic = 0.5*sum(v*v for v in q[1:4])/q[0]
            magnetic = 0.5*sum(v*v for v in q[10:13])
            pressure = (5/3-1)*((q[4]-kinetic)/volume-magnetic)
            error = max(error, abs(pressure-q[5]))
        require(error <= 1e-12, "gas pressure recovery")
        rows.append(dict(step=step, gas=gas.hexdigest(), full=full.hexdigest(),
                         magnetic=magnet.hexdigest(), digest=frame["sha256"],
                         budget=drift, pressure_error=error, field=frame["fields"]["drift"]))
    return dict(n=n, initial_b2=sample["initial_b2"], rows=rows)


def reference(path, grid):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == grid["digest"], "previous archive digest")
    ref = decode(lzma.decompress(data), grid["n"], original=True)
    require([r["digest"] for r in ref["rows"]] ==
            [r["sha256"] for r in grid["frames"]["frames"]], "previous frame digests")
    return ref


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print("COUPLED", json.dumps(decode(Path("coupled.bin").read_bytes(), int(sys.argv[1])),
                                    sort_keys=True, allow_nan=False))
    else:
        report = Path(sys.argv[1]).read_bytes()
        require(sha256(report).hexdigest() ==
                "381f1cfaf99952f70173a70b74e79ac1d8e23302701e5bf9eda0c1060eca8af1", "prior report")
        refs = [reference(Path(p), g) for p, g in zip(sys.argv[2:], json.loads(report)["grids"])]
        require(len(refs) == 2, "both prior archives required")
        print(json.dumps(refs, sort_keys=True, indent=2, allow_nan=False))
