"""Measure the work at fixed opening gas centroids using verified MPI records."""
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from statistics import median
import struct
import sys

import numpy as np
from scipy.spatial import cKDTree

RADII = (50, 100, 200, 400, 800)


def need(valid, name):
    if not valid:
        raise ValueError(name)


def fraction(part, total):
    return part/total if total else None


def load(side):
    run = json.loads(Path("mpi.json").read_bytes())
    match = json.loads(Path("profiles.json").read_bytes())
    count = side**3
    need(run["passed"] and match["side"] == run["side"] == side and
         match["a"] == .4 and match["code"] == "native" and
         match["radii"] == list(RADII) and len(match["groups"]) == 8,
         "matched apertures")
    raw = Path("state.bin").read_bytes()
    need(sha256(raw).hexdigest() == match["state"] == run["checkpoint"], "opening")
    gas = np.frombuffer(raw, "<f8", 16*count, 48).reshape(count, 16)
    mass = gas[:, 3]
    heat = gas[:, 7]-.5*(gas[:, 4:7]**2).sum(axis=1)/mass
    need((mass > 0).all() and (heat > 0).all(), "opening heat")
    data = Path("work.bin").read_bytes()
    _, _, strength = struct.unpack_from("<3d", data)
    raw = data[24:]
    checksum = sha256(raw).hexdigest()
    need([r["ranks"] for r in run["layouts"]] == [1, 3, 8] and
         all(r["sha256"] == checksum for r in run["layouts"]), "MPI results")
    row = np.frombuffer(raw, "<f8").reshape(count, 24)
    need(np.array_equal(row[:, 0].view("<u8"), np.arange(count)) and
         np.isfinite(row[:, 1:]).all(), "row order")
    pull = row[:, 1:4]
    norm = lambda x: np.linalg.norm(x, axis=1)
    for lag, value in [(row[:, 4:7], row[:, 22]), (row[:, 7:10], row[:, 23])]:
        test = strength*(pull*lag).sum(axis=1)
        need((abs(test-value) <= 1e-12*strength*norm(pull)*norm(lag)).all(), "work")
    return match, checksum, gas, heat, row


def report(side):
    match, checksum, gas, heat, row = load(side)
    a = match["a"]
    points = gas[:, 12:15] % 50.
    tree = cKDTree(points, boxsize=50.)
    old = row[:, 22]
    delta = row[:, 23]-old
    debt = row[:, 20]
    residual = debt-old

    def inventory(mask, prior=None):
        n = int(mask.sum())
        if prior is not None:
            need(n == prior["count"], "aperture count")
            for key, column in [("gas", gas[:, 3]), ("thermal", heat/a**2),
                                ("debt", gas[:, 10]/a**2)]:
                values = column[mask]
                need(abs(fsum(values)-prior[key]) <= 1e-12*fsum(abs(values)), key)
        h = fsum(heat[mask])
        w = fsum(old[mask])
        magnitude = fsum(abs(old[mask]))
        change = fsum(abs(delta[mask]))
        d = fsum(debt[mask])
        r = fsum(residual[mask])
        carried = fsum(abs(residual[mask]))
        need(abs(fsum((w, r, -d))) <= 1e-12*(magnitude+carried), "closing balance")
        return dict(count=n, heat=h, work=w, absolute_work=magnitude,
                    debt=d, remainder=r, absolute_remainder=carried,
                    absolute_change=change, signed_change=fsum(delta[mask]),
                    change_over_heat=fraction(change, h),
                    signed_over_heat=fraction(fsum(delta[mask]), h),
                    change_over_work=fraction(change, magnitude),
                    work_over_heat=fraction(magnitude, h),
                    work_share=fraction(magnitude, magnitude+carried),
                    peak_over_heat=float(max(abs(delta[mask])/heat[mask])) if n else None)

    groups = []
    for group in match["groups"]:
        center = np.array(group["centres"]["common"])
        diff = points-center
        distance2 = ((diff-50.*np.rint(diff/50.))**2).sum(axis=1)
        spheres = []
        for k, radius in enumerate(RADII):
            limit = radius/(1000*a)
            mask = distance2 <= limit**2
            indices = tree.query_ball_point(center, limit, return_sorted=True, workers=1)
            need(np.array_equal(indices, np.flatnonzero(mask)), "periodic selection")
            spheres.append(inventory(mask, group["profiles"]["common-centre"][k]))
        groups.append(dict(native=group["native"], id_sha256=group["id_sha256"], spheres=spheres))
    overall = inventory(np.ones(len(gas), dtype=bool))
    summaries = []
    for k, radius in enumerate(RADII):
        keys = ["change_over_work", "work_over_heat", "work_share", "peak_over_heat",
                "change_over_heat", "signed_over_heat"]
        values = {}
        for key in keys:
            sample = [g["spheres"][k][key] for g in groups if g["spheres"][k][key] is not None]
            values[key] = dict(n=len(sample), median=median(sample) if sample else None,
                               maximum=max(sample, default=None), minimum=min(sample, default=None))
        summaries.append(dict(radius=radius, **values))
    return dict(side=side, checkpoint=match["state"], work_digest=checksum, whole=overall,
                radii=RADII, groups=groups, summary=summaries)


if __name__ == "__main__":
    data = (json.dumps(report(int(sys.argv[1])), indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(data)
    print("Verified", sha256(data).hexdigest())
