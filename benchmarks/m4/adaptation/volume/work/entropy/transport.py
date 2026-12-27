#!/usr/bin/env python3
"""Replay the passive entropy transport of a synchronized periodic moving mesh."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re

DT, N, COUNT = 2**-20, 64, 4
CASES = ("off", "4", "8")
FIELDS = "m0 m1 v0 v1 before s0 sp s1 after up mean rhop".split()
ESTIMATES = ("up", "mean")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def close(x, y, label, tol=1e-13):
    require(abs(x-y) < tol, f"{label}: {x} vs {y}")
    return abs(x-y)


def numbers(parts, size):
    row = list(map(float, parts))
    require(len(row) == size and all(map(math.isfinite, row)), "numeric row")
    return row


def flux(left, right, rates, dv, shift=0., self_image=False):
    """Use cell densities and the reported predictor. The applied flux includes area."""
    rho, entropy = [], []
    for cell in (left, right):
        rho.extend([cell["m0"]/cell["v0"], cell["rhop"]])
        entropy.extend([cell["s0"]+shift, cell["sp"]+shift])
    dv = 0. if self_image else dv
    mass = DT*math.fsum(rates)/2 - dv*math.fsum(rho)/4
    correction = -dv*math.fsum(r*s for r, s in zip(rho, entropy))/4
    upwind, centred = [], []
    for j, rate in enumerate(rates):
        upwind.append(rate*entropy[j if rate >= 0 else j+2])
        centred.append(rate*(entropy[j]+entropy[j+2])/2)
    return (mass, correction, correction+DT*math.fsum(upwind)/2,
            correction+DT*math.fsum(centred)/2)


def summary(values):
    return dict(signed=math.fsum(values), absolute=math.fsum(map(abs, values)), minimum=min(values),
                maximum=max(values), negative=sum(x < 0 for x in values))


def balance(cells, faces):
    incoming = {i: [[], [], [], [], []] for i in cells}
    peak, different, reversal = 0., 0, 0
    peak_shift = 0.
    for (lo, hi, *_), (mass, a, b, dv, corr, up, mean) in faces.items():
        args = (cells[lo], cells[hi], (a, b), dv)
        exact = flux(*args, self_image=lo == hi)
        shifted = flux(*args, shift=3., self_image=lo == hi)
        for actual, expected in zip((mass, corr, up, mean), exact):
            peak = max(peak, close(actual, expected, "face transport"))
        for j, x in enumerate((up, mean)):
            peak = max(peak, close(shifted[j+2], x+3*mass, "reference change"))
        if lo != hi:
            for j, x in enumerate((mass, up, mean, shifted[2], shifted[3])):
                incoming[lo][j].append(-x)
                incoming[hi][j].append(x)
        reversal += int(a*b < 0)
        different += int(abs(up-mean) >= 1e-15)
    residual = {k: [] for k in ESTIMATES}
    changes, opening, closing, sensitivity = [], [], [], []
    for i, c in cells.items():
        require(incoming[i][0], "isolated cell")
        delta = c["m1"]*c["s1"]-c["m0"]*c["s0"]
        changes.append(delta)
        opening.append(c["m0"]*(c["s0"]-c["before"]))
        closing.append(c["m1"]*(c["after"]-c["s1"]))
        close(c["s0"], c["before"], "opening pressure", 1e-11)
        close(c["s1"], c["after"], "closing pressure", 1e-11)
        transfers = list(map(math.fsum, incoming[i]))
        peak = max(peak, close(c["m1"]-c["m0"], transfers[0], "cell mass"))
        shifted_delta = c["m1"]*(c["s1"]+3.)-c["m0"]*(c["s0"]+3.)
        for j, name in enumerate(ESTIMATES, 1):
            peak = max(peak, close(c[name], transfers[j], "cell entropy transport"))
            value = delta-transfers[j]
            residual[name].append(value)
            peak_shift = max(peak_shift, close(shifted_delta-transfers[j+2], value,
                                                "cell reference change"))
        sensitivity.append(c["up"]-c["mean"])
    for values in residual.values():
        close(math.fsum(values), math.fsum(changes), "periodic entropy", 1e-11)
    return dict(face_count=len(faces), stage_sign_changes=reversal, distinct_estimates=different,
                max_replay_error=peak, max_cell_shift_error=peak_shift,
                peak_volume_correction=max(abs(f[3]) for k, f in faces.items() if k[0] != k[1]),
                absolute_gcl_transport=math.fsum(abs(f[4]) for f in faces.values()),
                change=summary(changes), kicks=summary(opening+closing), opening=summary(opening),
                closing=summary(closing), method_difference=summary(sensitivity),
                residual={k: summary(v) for k, v in residual.items()})


def read(raw, case):
    stream = iter(raw.decode("ascii").splitlines())

    def take(name, size):
        parts = next(stream, "").split()
        require(len(parts) == size+1 and parts[0] == name, f"invalid {name} row")
        return parts[1:]

    key, dt, count, cells, dm = take("FACE_ENTROPY_V1", 5)
    require(key == case and float(dt) == DT and int(count) == COUNT and int(cells) == int(dm) == N,
            "case, clock or size")
    previous, first, history = None, None, []
    support = None
    for step in range(1, COUNT+1):
        k, start, end, size, number, ref, trial = take("STEP", 7)
        require(int(k) == step and float(start) == (step-1)*DT and float(end) == step*DT
                and int(size) == N and int(number) > 0 and re.fullmatch("[0-9a-f]{64}", ref)
                and ref == trial, "wrong boundary or witness")
        cells, faces = {}, {}
        for _ in range(N):
            owner, *parts = take("CELL", 1+len(FIELDS))
            i = int(owner)
            require(0 <= i < N and i not in cells, "owner")
            cells[i] = c = dict(zip(FIELDS, numbers(parts, len(FIELDS))))
            require(min(c[k] for k in ("m0", "m1", "v0", "v1", "rhop")) > 0, "positive state")
            if previous:
                for a, b in (("m0", "m1"), ("v0", "v1"), ("before", "after")):
                    close(c[a], previous[i][b], "continuity", 1e-11)
        for v in ("v0", "v1"):
            close(math.fsum(c[v] for c in cells.values()), 1., "periodic volume", 1e-11)
        if first is None:
            first = [(cells[i]["m0"], cells[i]["v0"], cells[i]["before"]) for i in range(N)]
        for m in ("m0", "m1"):
            close(math.fsum(c[m] for c in cells.values()), math.fsum(c[0] for c in first),
                  "periodic mass", 1e-11)
        for _ in range(int(number)):
            parts = take("FACE", 12)
            key = tuple(map(int, parts[:5]))
            require(key not in faces and key[0] in cells and key[1] in cells and key[0] < key[1],
                    "duplicate or invalid image")
            faces[key] = numbers(parts[5:], 7)
        if support is None:
            support = set(faces)
        require(support == faces.keys(), "changed face support")
        result = balance(cells, faces)
        result.update(step=step, checkpoint=ref)
        history.append(result)
        previous = cells
    require(take("END", 1) == [str(COUNT)] and next(stream, None) is None, "completion")
    require(max(h["peak_volume_correction"] for h in history) > 0, "no geometric correction")
    return first, history


def review(directory):
    meta = json.loads((directory/"provenance.json").read_bytes())
    binary = meta["binaries"]["adaptive-gravity"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]),
            "binary or source identity")
    initial, results = None, {}
    for case in CASES:
        run = meta["runs"][case]
        raw = (directory/(case+".txt")).read_bytes()
        require(run["args"] == ["timeout", "900", "./solver", "entropy", case, "1"]
                and run["inputs"] == {"solver": binary} and run["cpu"] == run["threads"] == 1
                and run["memory"] == "4Gi" and run["return_code"] == 0
                and sha256(raw).hexdigest() == run["archived_sha256"]
                and run["trailing_lfs_removed"] in (0, 1)
                and sha256(raw+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
                case+" receipt")
        first, rows = read(raw, case)
        require(initial is None or initial == first, "changed initial conditions")
        initial = first
        results[case] = dict(steps=rows, change=math.fsum(h["change"]["signed"] for h in rows),
                             residual_l1={k: math.fsum(h["residual"][k]["absolute"] for h in rows)
                                          for k in ESTIMATES},
                             method_difference_l1=math.fsum(h["method_difference"]["absolute"] for h in rows))
    return dict(binary=binary, revision=meta["revision"], cases=results, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    print(json.dumps(review(parser.parse_args().rows), indent=2, sort_keys=True, allow_nan=False))
