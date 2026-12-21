"""Audit one synchronized interval of the 50 Mpc/h, 128^3 TreePM experiment."""

import csv
import hashlib
import json
import math
import sys
from itertools import groupby
from pathlib import Path

N = 128**3
MASS = 0.5093952007948054
INITIAL = "618a25421bb060f34b73902ea642f1feb3249a75b8ee2cdcbe295d006ffc88ff"
CONFIG = "b7461494b35da19400a903871d2bf98e70b665cc655f0cec1ada4c386158de1b"


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for buf in iter(lambda: f.read(1048576), b""):
            h.update(buf)
    return h.hexdigest()


def inventory(path, scale):
    def chunks():
        batch = []
        with path.open() as f:
            assert next(f).strip() == "id,mass,x,y,z,vx,vy,vz,qx,qy,qz"
            for i, line in enumerate(f, 1):
                key, raw = line.split(",", 1)
                m, x, y, z, vx, vy, vz, qx, qy, qz = map(float, raw.split(","))
                assert int(key) == i and m == MASS
                assert 0 <= x < 50 and 0 <= y < 50 and 0 <= z < 50
                assert all(map(math.isfinite, (vx, vy, vz, qx, qy, qz)))
                assert (vx, vy, vz) == (qx / scale, qy / scale, qz / scale)
                batch.append((m*qx, m*qy, m*qz, m*math.sqrt(qx*qx + qy*qy + qz*qz)))
                if len(batch) == 4096:
                    yield tuple(map(math.fsum, zip(*batch)))
                    batch.clear()
            assert i == N and not batch

    return list(map(math.fsum, zip(*chunks())))


def clock(run, start, end):
    with (run / "snapshots.csv").open() as f:
        first, last = csv.DictReader(f)
    for index, (row, a) in enumerate(((first, start), (last, end))):
        assert int(row["snapshot"]) == index and float(row["scale_factor"]) == a
        assert abs(float(row["redshift"]) - (1/a - 1)) < 1e-12
    assert start < end and int(first["step"]) == 0
    steps, multi, highest, pairs = 0, 0, 0, 0
    with (run / "block_timesteps.csv").open() as f:
        for key, group in groupby(csv.DictReader(f), lambda r: int(r["step"])):
            steps += 1
            rows = list(group)
            finish = float(rows[0]["scale_end"])
            assert key == steps and 0 < math.log(finish/start) <= 0.00500000000001
            assert len(rows) <= 9
            counts, kicks = [], []
            for b, row in enumerate(rows):
                assert int(row["bin"]) == b and float(row["scale_start"]) == start
                assert float(row["scale_end"]) == finish
                assert int(row["finest_intervals"]) == 1 << (len(rows)-1)
                assert int(row["mesh_evaluations"]) == 1
                counts.append(int(row["particles"]))
                kicks.append(int(row["pair_kicks"]))
            assert sum(counts) == N and min(counts) >= 0 and counts[-1] > 0
            assert min(kicks) >= 0 and sum(kicks) > 0
            pairs += sum(kicks)
            highest = max(highest, len(rows)-1)
            multi += sum(n > 0 for n in counts) > 1
            start = finish
    assert steps == int(last["step"]) and start == end
    return dict(steps=steps, mixed_steps=multi, highest_bin=highest, pair_kicks=pairs)


def audit(run, end, previous):
    assert digest(run / "configuration.txt") == CONFIG
    before, after = run / "particles-0000.csv", run / "particles-0001.csv"
    if previous is None:
        assert digest(before) == INITIAL
        start = 1/64
        initial = inventory(before, start)
    else:
        prev = json.loads(previous.read_text())
        assert digest(before) == prev["sha256"]
        start, initial = prev["a"], prev["initial"]
    result = clock(run, start, end)
    state = inventory(after, end)
    drift = math.sqrt(sum((a-b)**2 for a, b in zip(state[:3], initial[:3]))) / initial[3]
    assert drift < 1e-10
    result.update(a=end, initial=initial, momentum=state[:3], drift=drift, sha256=digest(after))
    return result


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) not in (3, 4):
        sys.exit("Run python3 verify_segment.py RUN END_A [PREVIOUS_JSON] without -O")
    prior = Path(sys.argv[3]) if len(sys.argv) == 4 else None
    print(json.dumps(audit(Path(sys.argv[1]), float(sys.argv[2]), prior), allow_nan=False))
