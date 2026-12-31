"""Split scalar interactions into field evolution and nonlinear measurement."""
import argparse
import hashlib
import io
import json
import lzma
import math
from pathlib import Path
import struct

PARTS = ("mean", "jump", "both")
METRICS = ("energy", "axial")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_pair(raw, n):
    stream = io.BytesIO(raw)
    require(stream.readline(80) == f"PAIRED_TUBE_1 {n}\n".encode(), "pair header")
    frames = []
    for step in (0, 4*n):
        require(stream.read(8) == struct.pack("<Q", step), "frame index")
        buf = stream.read(208*2*n**3)
        require(len(buf) == 208*2*n**3, "missing cells")
        # A, scalar, B and three divergence estimators follow the six gas values.
        rows = list(struct.iter_unpack("<80x3d56x3d24x", buf))
        first = [row[:3] for row in rows]
        second = [row[3:] for row in rows]
        require(step or first == second, "different seeds")
        frames.append((first, second))
    require(not stream.read(1), "unexpected frame")
    return frames[0][0], frames[1][0], frames[1][1]


def split(seed, states):
    count = len(seed)
    require(count and set(states) == {"drift", *PARTS} and
            all(len(x) == count for x in states.values()), "field sizes")
    start = math.fsum(x*x for b in seed for x in b)
    require(start > 0 and math.isfinite(start), "zero or invalid seed")
    drift, mean, jump, both = (states[k] for k in ("drift", *PARTS))
    additive = [tuple(math.fsum((m, j, -d)) for d, m, j in zip(*triplet))
                for triplet in zip(drift, mean, jump)]

    def rms(a, b):
        return math.sqrt(math.fsum((x-y)**2 for p, q in zip(a, b)
                                    for x, y in zip(p, q))/start)

    def measures(b):
        energy = math.fsum(x*x for v in b for x in v)/start
        axial = math.fsum(abs(2*z-x) for x, _, z in b)/math.sqrt(5*count*start)
        return dict(energy=energy, axial=axial)

    metrics = {k: measures(v) for k, v in dict(states, additive=additive).items()}
    output = dict(rms=dict(mean_minus_drift=rms(mean, drift),
                           jump_minus_drift=rms(jump, drift),
                           both_minus_additive=rms(both, additive)))
    for k in METRICS:
        x = {name: row[k] for name, row in metrics.items()}
        evolution = x["both"]-x["additive"]
        measurement = math.fsum([x["additive"], -x["mean"], -x["jump"], x["drift"]])
        output[k] = dict(terms=x, evolution=evolution, measurement=measurement,
                         interaction=evolution+measurement)
    return output


def analyze(root, report):
    case = report["case"]
    require(case in ("short-16", "short-32"), "unregistered comparison")
    n = int(case[-2:])
    states, initial = {}, None
    for part in PARTS:
        path = root/f"{case}-{part}"/"pairs.bin.xz"
        packed = path.read_bytes()
        expected = report["runs"][part]["files"][path.name]
        require(hashlib.sha256(packed).hexdigest() == expected, "different archive")
        seed, drift, replay = read_pair(lzma.decompress(packed), n)
        if initial is None:
            initial, states["drift"] = seed, drift
        require(seed == initial and drift == states["drift"], "different reference field")
        states[part] = replay
    output = split(initial, states)
    for k in METRICS:
        row = output[k]
        for name in states:
            previous = report["frames"][name][-1]
            require(previous["t"] == 1/16 and abs(previous[k]-row["terms"][name]) <= 1e-11,
                    "inconsistent endpoint")
        expected = report["comparison"][k]["interaction"]
        require(abs(row["interaction"]-expected) <= 1e-11, "interaction mismatch")
    return dict(case=case, **output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    print(json.dumps(analyze(args.root, json.loads(args.report.read_bytes())), indent=2,
                     sort_keys=True, allow_nan=False))
