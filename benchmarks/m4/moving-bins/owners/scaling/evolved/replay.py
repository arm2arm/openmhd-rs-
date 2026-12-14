"""Audit one native switched-clock wave and compare exact moving volume means."""
import argparse
import gzip
import json
from hashlib import sha256
from pathlib import Path

import numpy as np

from boxes import BOOST, GUIDE, boxes, divergence, harmonic

ROOT = Path(__file__).resolve().parents[6]
ARCHIVE = ROOT/"tests/reference/m3_moving_owners"
INITIAL = ARCHIVE/"628eb9b642"
SCALING = ARCHIVE/"92d54e5f1a"
GRID = (8, 16, 24, 32)
OPS = ("linear", "mean", "limited")
END = 1/512


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return sha256(raw).hexdigest()


def check(error, limit, label):
    worst = float(np.max(np.abs(error)))
    require(worst <= limit, f"{label} discrepancy {worst:.9g}")
    return worst


def clocks(text, n, windows, frame):
    require(n in GRID and windows in (4, 8) and
            (frame == "rest" or (frame == "boost" and n <= 16 and windows == 4)), "case")
    rows = iter(text.splitlines())
    require(next(rows, "") == f"WAVE {n} {windows} {frame}", "identity")
    count = n**3
    minimum = np.array([np.inf, np.inf])
    maximum = np.zeros(7)
    for step in range(4*windows+1):
        if step:
            row = next(rows, "").split()
            require(len(row) == 18 and row[:2] == ["TICK", str(step)], "tick record")
            require(float(row[2]) == step*END/(4*windows), "tick time")
            phase = step % 4
            active = (count, 0, count//2, 0)[phase]
            mixed = 2*n*n if active else 0
            faces = (3*count, 0, 3*count//2+n*n, 0)[phase]
            pending = 2*n*n if phase >= 2 else 0
            require(list(map(int, row[3:9])) == [count//2, count//2, active, faces, mixed, pending],
                    "cell or face clocks")
            q = np.array(row[9:], dtype=float)
            require(np.isfinite(q).all() and (q[:2] > 0).all(), "tick thermodynamics")
            minimum = np.minimum(minimum, q[:2])
            maximum = np.maximum(maximum, np.abs(q[2:]))
        if step % windows == 0:
            row = next(rows, "").split()
            require(len(row) == 3 and row[0] == "STATE" and
                    float(row[1]) == step*END/(4*windows) and int(row[2]) == count, "snapshot time")
    require(next(rows, None) is None, "trailing record")
    require(maximum[0] <= 1e-12 and maximum[1] <= 1e-9 and max(maximum[2:]) <= 1e-10,
            "volume, projection or conservation")
    return dict(ticks=4*windows, minimum=minimum.tolist(), gcl=maximum[0],
                projection=maximum[1], budget=maximum[2:].tolist())


def statistics(data, volume):
    return dict(peak=float(np.max(np.abs(data))), rms=float(np.sqrt(np.mean(data**2))),
                volume_rms=float(np.sqrt(np.sum(volume*data**2))),
                integral=float(np.sum(volume*data)))


def measure(row, n, t, frame):
    require(row.shape == (n, n, n, 26) and np.isfinite(row).all(), "record shape or nonfinite cell")
    require(np.array_equal(row[..., 0].ravel(), np.arange(n**3)), "cell order")
    x, center, width = boxes(n, t)
    boost = BOOST if frame == "boost" else np.zeros(3)
    volume = np.prod(width, axis=-1)
    errors = dict(position=check(row[..., 1:4]-t*boost-x, 2e-12, "position"),
                  centroid=check(row[..., 4:7]-t*boost-center, 2e-12, "centroid"),
                  volume=check(row[..., 7]/volume-1, 2e-12, "volume"))
    mass = row[..., 8]
    require((mass > 0).all() and (row[..., 13] > 0).all(), "mass or pressure")
    actual, exact = row[..., 14:17], harmonic(center, width, t)
    errors["exact"] = check(row[..., 17:20]-exact, 2e-12, "analytic field")
    errors["guide"] = check(np.sum(actual*volume[..., None], axis=(0, 1, 2))-GUIDE, 1e-10, "mean field")
    velocity = row[..., 9:12]/mass[..., None]-boost

    def norm(data):
        return float(np.sqrt(np.sum(volume[..., None]*data**2)))

    result = dict(time=t, field=norm(actual-exact), momentum=norm((mass/volume)[..., None]*velocity-(exact-GUIDE)),
                  density=norm((mass/volume-1)[..., None]), volume_spread=float(np.ptp(volume)*n**3),
                  totals=np.sum(row[..., 8:13], axis=(0, 1, 2)).tolist(), errors=errors)
    arrays = {}
    for kind, field, i in (("measured", actual, 20), ("analytic", exact, 23)):
        values = row[..., i:i+3]
        errors[kind] = check(values-divergence(field, width), 1e-10, kind+" divergence")
        check(np.sum(values[..., 1:]*volume[..., None], axis=(0, 1, 2)), 2e-12, kind+" flux integral")
        arrays[kind] = values
    arrays["difference"] = arrays["measured"]-arrays["analytic"]
    for kind, values in arrays.items():
        result[kind] = {op: statistics(values[..., j], volume) for j, op in enumerate(OPS)}
    return result


def compare_archive(states, n, windows, frame):
    # Both archives hold unweighted RMS divergence. Compare like with like.
    p = INITIAL/f"n{n}.txt"
    info = json.loads((INITIAL/"checks.json").read_bytes())
    require(sha(p.read_bytes()) == info["runs"][str(n)]["outputs"]["trace.txt"]["sha256"],
            "initial source")
    lines = p.read_text().splitlines()
    initial = states[0]
    gaps = {"initial": check(initial["field"]-float(lines[0].split()[3]), 2e-12, "initial field")}
    for index, line in enumerate(lines[1:]):
        tag, field, op, *ref = line.split()
        require((tag, field, op) == ("DIV", ("analytic", "projected")[index//3], OPS[index % 3]),
                "initial order")
        values = initial["measured" if field == "projected" else "analytic"][op]
        err = check([values[k]-float(x) for k, x in zip(("peak", "rms", "integral"), ref, strict=True)],
                    2e-12, "initial divergence")
        gaps["initial"] = max(gaps["initial"], err)
    if n <= 16 and windows == 4 and frame == "rest":
        key = {8: "2314.json.gz", 16: "2315.json.gz"}[n]
        packed = (SCALING/key).read_bytes()
        require(sha(packed) == json.loads((SCALING/"checks.json").read_bytes())["hashes"][key],
                "scaling source")
        run = json.loads(gzip.decompress(packed))["runs"]["serial"]
        for i, (state, line) in enumerate(zip(states[1:], run["reports"][0]["DIVB"], strict=True), 1):
            row = line.split()
            require(row[:3] == ["DIVB", "0", str(4*i)] and float(row[3]) == state["time"]
                    and int(row[4]) == n**3 and len(row) == 15, "scaling order")
            now = [state["measured"][op][k] for op in OPS for k in ("peak", "rms", "integral")]
            gaps[f"window{i}"] = check(np.array(now)-np.array(row[5:14], float), 1e-10, "scaling")
    return gaps


def review(n, windows, frame, text, raw):
    counts = clocks(text, n, windows, frame)
    require(len(raw) == 5*n**3*26*8, "wrong cell count")
    rows = np.frombuffer(raw, dtype="<f8").reshape(5, n, n, n, 26)
    states = [measure(cells, n, i*END/4, frame) for i, cells in enumerate(rows)]
    totals = np.array([s["totals"] for s in states])
    drift = check(totals-totals[0], 1e-10, "totals")
    require(states[-1]["volume_spread"] > 0, "stationary cells")
    return dict(n=n, windows=windows, frame=frame, counts=counts, states=states,
                archive=compare_archive(states, n, windows, frame), total_change=drift,
                cells=sha(raw), ticks=sha(text.encode()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("side", type=int)
    p.add_argument("windows", type=int)
    p.add_argument("frame")
    p.add_argument("ticks", type=Path)
    p.add_argument("cells", type=Path)
    a = p.parse_args()
    print(json.dumps(review(a.side, a.windows, a.frame, a.ticks.read_text(), a.cells.read_bytes()),
                     sort_keys=True, allow_nan=False))
