"""Tail of the work differences in the saved one-step MPI comparisons."""
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import sys

import numpy as np

from apertures import load, need, RADII

LIMITS = np.array([1e-6, 1e-5, 1e-4, 1e-3, 1e-2])


def measure(side):
    match, checksum, gas, opening, row = load(side)
    profile = json.loads(Path("profile.json").read_bytes())
    need(profile["work_digest"] == checksum and profile["checkpoint"] == match["state"]
         and profile["side"] == side and profile["radii"] == list(RADII), "provenance")
    nearest = np.full(len(gas), np.inf)
    for group, old in zip(match["groups"], profile["groups"], strict=True):
        need(group["id_sha256"] == old["id_sha256"], "halo ID")
        r = (gas[:, 12:15]-group["centres"]["common"]+25.) % 50.-25.
        radius = np.linalg.norm(r, axis=1)*1000*match["a"]
        nearest = np.minimum(nearest, radius)
        for limit, sphere in zip(RADII, old["spheres"], strict=True):
            need(np.count_nonzero(radius <= limit) == sphere["count"], "sphere")
    inside = nearest <= RADII[-1]
    mass = gas[:, 3]
    closing = row[:, 17]-.5*(row[:, 14:17]**2).sum(axis=1)/row[:, 13]
    need((closing > 0).all() and (opening > 0).all(), "positive heat")
    delta = row[:, 23]-row[:, 22]
    change = np.abs(delta)
    fields = dict(mass=mass, heat=opening, change=change)
    totals = {k: fsum(x) for k, x in fields.items()}
    need(totals["change"] == profile["whole"]["absolute_change"] and
         totals["heat"] == profile["whole"]["heat"], "totals")

    def distribution(heat):
        ratio = change/heat
        bins = np.searchsorted(LIMITS, ratio, side="right")
        for key, x in fields.items():
            total = fsum(fsum(x[bins == i]) for i in range(len(LIMITS)+1))
            need(abs(total/totals[key]-1) <= 1e-12, key)
        rows = []
        for i, cut in enumerate(LIMITS):
            mask = bins > i
            need(np.array_equal(mask, ratio >= cut), "threshold")
            rows.append(dict(limit=cut, count=int(mask.sum()), inside=int((mask & inside).sum()),
                             fractions={k: fsum(x[mask])/totals[k] for k, x in fields.items()}))
        j = int(np.argmax(ratio))
        peak = dict(index=j, ratio=ratio[j], distance_kpc_h=nearest[j],
                    opening=opening[j], closing=closing[j], delta=delta[j], mass=mass[j])
        return dict(peak=peak, thresholds=rows)

    before = distribution(opening)
    need(before["peak"]["ratio"] == profile["whole"]["peak_over_heat"], "peak")
    # Change only the closing tracer. No heat has been paid from it yet.
    old = closing+row[:, 20] <= 0
    new = closing+(row[:, 20]+delta) <= 0
    return dict(side=side, work_digest=checksum, checkpoint=match["state"],
                whole=totals, opening=before, closing=distribution(closing),
                inside=int(inside.sum()), balance=dict(nonpositive=int(old.sum()),
                positive_to_nonpositive=int((~old & new).sum()),
                nonpositive_to_positive=int((old & ~new).sum())))


if __name__ == "__main__":
    data = (json.dumps(measure(int(sys.argv[1])), indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(data)
    print("Verified", sha256(data).hexdigest())
