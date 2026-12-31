"""Read-only comparison of one-sided mass fluxes against resolved planar faces."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from front import MODES, SEEDS, prior, receipts, require
from mass import ENDS, check, content, digest, numbers, parse, read, verify_jump

CLASSES = ("upstream", "cut", "downstream")
VARIABLES = tuple(s+"_"+v for s in ("inner", "outer") for v in ("rho", "u", "p"))
METHODS = ("native", "inner", "outer", "both", *VARIABLES)
WINDOWS = (("earlier", 0., .30), ("main", .30, .55), ("recovery", .55, .65),
           ("wide", .30, .65))


def record(lines, step, end, zone, worst):
    i, j, k, n, *data = read(lines, "FRONT", 33)
    require((int(i), int(j), int(k)) == (step, end, zone), "front order")
    count = int(n)
    weight, target, residual, *vals = numbers(data)
    require(count >= 0 and weight >= 0. and (count > 0) == (weight > 0.), "face count")
    if not count:
        require(not any([target, residual, *vals]), "empty class")
    check(worst, "patch flux", residual)
    row = dict(step=step, end=ENDS[end], zone=CLASSES[zone], faces=count,
               weight=weight, target=target, residual=residual)
    for method, signed, absolute in zip(METHODS, vals[:10], vals[10:20]):
        require(abs(signed) <= absolute + 1e-14, "absolute error")
        row[method] = signed
        row[method + "_abs"] = absolute
    for name, value in zip(VARIABLES, vals[20:]):
        row[name + "_sum"] = value
    return row


def decode(mode, seed, text, jump):
    tag = f"{mode}-{seed}"
    archive = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    records = list(content(text))
    plain = [line for line in records if not line.startswith("FRONT ")]
    earlier = list(content(archive))
    require(plain[:plain.index("ok")+1] == earlier[:earlier.index("ok")+1],
            "replay differs from archived fluxes or restarts")
    stages, steps, worst = parse(mode, seed, archive, jump)
    lines = iter(line for line in records if line.startswith("FRONT "))
    bins = []
    for i, step in enumerate(steps):
        for j, end in enumerate(ENDS):
            rows = [record(lines, i, j, k, worst) for k in range(3)]
            archived = [q for q in stages if q["step"] == i and q["end"] == end]
            require(len(archived) == 2, "wrong boundary partition")
            for key in ("faces", "target", "native", "native_abs"):
                check(worst, "class " + key,
                      fsum(q[key] for q in rows) - fsum(q[key] for q in archived))
            bins.extend(dict(r, start=step["start"], stop=step["stop"]) for r in rows)
    require(next(lines, None) is None, "extra record")
    return bins, steps, worst


def combine(rows):
    result = {"faces": sum(q["faces"] for q in rows)}
    for key in ("weight", "target", *METHODS, *(v + "_abs" for v in METHODS)):
        result[key] = fsum(q[key] for q in rows)
    for var in VARIABLES:
        result[var+"_mean"] = (fsum(q[var+"_sum"] for q in rows) / result["weight"]
                               if result["weight"] > 0. else None)
    return result


def compare(case, stages, label, lo, hi):
    samples = [q for q in stages if lo <= q["start"] < hi]
    require(samples and samples[-1]["stop"] >= hi-1e-12, "incomplete window")
    rows, flags = [], []
    full = combine(samples)
    require(full["native_abs"] > 0., "empty window")
    for zone in (*CLASSES, "all"):
        q = combine([r for r in samples if zone == "all" or r["zone"] == zone])
        if q["faces"] == 0:
            continue
        category = dict(case, window=label, zone=zone)
        share = q["native_abs"]/full["native_abs"]
        dominant = zone != "all" and share > .5 and q["native"]*full["native"] > 0.
        rows.append(dict(category, start=samples[0]["start"], stop=samples[-1]["stop"],
                         share=share, dominant=dominant, **q))
        for key in METHODS[1:]:
            delta = (1-abs(q[key]/q["native"])) if q["native"] else None
            absolute = (1-q[key+"_abs"]/q["native_abs"]) if q["native_abs"] else None
            passed = (key != "both" and delta is not None and absolute is not None
                      and min(delta, absolute) >= .20)
            flags.append(dict(category, method=key, net_reduction=delta,
                              absolute_reduction=absolute, flagged=passed))
    return rows, flags


def verify():
    packets = receipts()
    controls = packets["controls"]
    jump = numbers(read(content(controls["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    observed = controls["observer"].splitlines()
    plain, traced = (digest(iter([next(l for l in observed if l.startswith(tag+" "))]), tag)
                     for tag in ("PLAIN", "TRACED"))
    require(plain == traced, "changed restart")
    data = {key: [] for key in ("cases", "stages", "windows", "screens")}
    for mode in MODES:
        for seed in SEEDS:
            case = dict(mode=mode, seed=seed)
            bins, steps, checks = decode(mode, seed, packets["profiles"][f"{mode}-{seed}"], jump)
            data["cases"].append(dict(case, steps=len(steps), **checks))
            data["stages"].extend(dict(case, **q) for q in bins)
            for label, lo, hi in WINDOWS:
                rows, flags = compare(case, bins, label, lo, hi)
                data["windows"].extend(rows)
                data["screens"].extend(flags)
    return data


def pick(rows, **keys):
    return [q for q in rows if all(q[k] == v for k,v in keys.items())]


def report(data):
    cases = data["cases"]
    print("Matching steps", sum(q["steps"] for q in cases), "faces",
          sum(q["faces"] for q in data["stages"]))
    for key in cases[0]:
        if key not in ("mode", "seed"):
            take = min if key.endswith("_min") else max
            print("min" if take is min else "max", key, take(q[key] for q in cases))
    for label, _, _ in WINDOWS:
        for zone in (*CLASSES, "all"):
            rows = pick(data["windows"], window=label, zone=zone)
            if not rows:
                continue
            flags = pick(data["screens"], window=label, zone=zone)
            passed = [m for m in METHODS[1:] if sum(q["flagged"] for q in pick(flags,method=m)) == 6]
            print(label, zone, "dominant tiles", sum(q["dominant"] for q in rows),
                  "of", len(rows), "all six flagged", passed)
            for mode in MODES:
                group = pick(rows, mode=mode)
                if not group:
                    continue
                print(mode, "tiles", len(group), "faces", sum(q["faces"] for q in group),
                      "share", *(f'{q["share"]:.5f}' for q in group))
                for method in METHODS:
                    print(f'  {method:11} {mean(q[method] for q in group):+.8f}',
                          f'{mean(q[method+"_abs"] for q in group):+.8f}')
                print("  state errors", *(f'{mean(q[k+"_mean"] for q in group):+.6f}'
                                          for k in VARIABLES))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    folder = parser.parse_args().csv
    data = verify()
    report(data)
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
        for key, rows in data.items():
            with (folder / (key + ".csv")).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
