"""Paired, equal-time replay on fixed grids with no PM acceleration."""
import argparse
from hashlib import sha256
import json
from math import log2
from pathlib import Path

import numpy as np

from induction import MEAN, measure, near
from magnetic_spectrum import AXES, spectrum
from moving import require
from resolution import validate

SUBS = (4, 8, 16)


def checked(folder):
    lines = (folder/"output.sha256").read_text().splitlines()
    sums = {name: h for h, name in (line.split() for line in lines)}
    require(len(lines) == 4 and set(sums) == {"job", "trace", "err", "results.json"},
            "unexpected files")
    raw = {}
    for k, expected in sums.items():
        data = (folder/k).read_bytes()
        require(sha256(data).hexdigest() == expected, "altered "+k)
        raw[k] = data
    require(not raw["err"], "nonempty stderr")
    return raw


def paired(root, prior, n, clock, sub):
    name = f"{sub}-{n}-{clock}"
    raw = checked(root/(name+"-1"))
    case = ("fixed", clock, "off")
    jobs = []
    for repeat in (1, 2):
        if sub == 4:
            other = checked(prior/f"{n}-fixed-{clock}-off-{repeat}")
            old, *parts = other["job"].decode().split()
            require(parts == [str(n), "4", *case, str(repeat)], "prior job")
            jobs.append(int(old))
        else:
            other = checked(root/f"{name}-{repeat}")
        job, *parts = (raw if sub == 4 else other)["job"].decode().split()
        threads = {8: 1, 16: 3, 32: 8}[n]
        require(parts == [str(n), str(threads), *case, str(1 if sub == 4 else repeat),
                          str(sub)], "job shape")
        if sub != 4 or repeat == 1:
            jobs.append(int(job))
        require(all(raw[k] == other[k] for k in ("trace", "results.json")), "repeat")
    require(len(set(jobs)) == len(jobs), "duplicate job")
    frames = []

    def observe(step, a, b, reported):
        require(step == len(frames), "frame order")
        modes = spectrum(a, b, reported)
        frames.append((b.copy(), reported.copy(), modes))

    report = measure(case, raw["trace"], side=n, norms=True, subdivisions=sub, observe=observe)
    report["case"] = list(report["case"])  # match the persisted JSON array
    validate(report, n, case, sub)
    require(report == json.loads(raw["results.json"]), "independent replay changed")
    for reading, (_, _, symbol) in zip(report["frames"], frames, strict=True):
        reading["symbol"] = symbol
    return dict(jobs=jobs, **report), frames


def rms_vector(field):
    return float(np.sqrt(np.mean((field*field).sum(axis=-1))))


def difference(left, right):
    a, d, _ = left
    b, e, _ = right
    return dict(field=rms_vector(a-b), div_rms=np.sqrt(np.mean((d-e)**2, axis=AXES)).tolist(),
                peak_change=(np.abs(e).max(axis=AXES)-np.abs(d).max(axis=AXES)).tolist())


def compare(root, prior, n, clock):
    reports, states = {}, {}
    for sub in SUBS:
        reports[str(sub)], states[sub] = paired(root, prior, n, clock, sub)
        near(states[sub][0][0], MEAN, "initial field")
        near(states[sub][0][1], 0., "initial div")
    changes = []
    for step in range(1, 5):
        a, b, c = [states[sub][step] for sub in SUBS]
        lo, hi = difference(a, b), difference(b, c)
        order = log2(lo["field"]/hi["field"]) if lo["field"] and hi["field"] else None
        changes.append(dict(time=step/512, first=lo, second=hi,
                            order=order, induced=rms_vector(c[0]-MEAN)))
    return dict(side=n, clock=clock, series=reports, comparison=changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("prior", type=Path)
    parser.add_argument("side", type=int, choices=(8, 16, 32))
    parser.add_argument("clock", choices=("fast", "mixed"))
    args = parser.parse_args()
    print(json.dumps(compare(args.root, args.prior, args.side, args.clock),
                     sort_keys=True, allow_nan=False))
