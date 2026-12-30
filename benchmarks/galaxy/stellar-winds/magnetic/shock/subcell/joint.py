"""Verify joint reconstruction, replay every previous row and score fixed windows."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from subcell import MODES, SEEDS, prior, receipts, require
from handoff import CLASSES, WINDOWS, pick, trajectory
from mass import ENDS, check, content, digest, numbers, read, verify_jump

CANDIDATES = ("area", "margin", "balanced", "mixed")
METHODS = ("native", *CANDIDATES, "true_cuts")
COUNTS = ("faces", "supported", "bracketed", "mixed_faces", "invalid")
WEIGHTS = ("weight", "area_shift", "margin_shift", "area_mismatch", "margin_mismatch")
RESIDUALS = ("polygon", "volumes", "integrals", "reverse", "replay")
FIELDS = ("mass", "absolute", "momentum", "energy")


def record(lines, old, worst):
    i, j, k, *values = read(lines, "SUBCELL", 42)
    require((int(i), int(j), int(k)) ==
            (old["step"], ENDS.index(old["end"]), CLASSES.index(old["zone"])), "stage order")
    counts = dict(zip(COUNTS, map(int, values[:5])))
    require(counts["faces"] == old["faces"] and
            0 <= counts["bracketed"] <= counts["supported"] <= old["faces"] and
            min(counts["mixed_faces"], counts["invalid"]) >= 0 and
            counts["mixed_faces"] + counts["invalid"] <= counts["supported"], "support counts")
    data = numbers(values[5:])
    require(all(v >= 0 for v in data[:10]), "negative unsigned term")
    if not counts["faces"]:
        require(not any(data), "nonempty contributions")
    for key, v in zip(RESIDUALS, data[:5]):
        check(worst, "joint " + key, v)
    row = {key: old[key] for key in ("step", "end", "zone", "start", "stop", "target")}
    row.update(counts)
    row.update(zip(WEIGHTS, data[5:10]))
    check(worst, "joint weight", row["weight"] - old["weight"])
    for j, method in enumerate(METHODS):
        signed, absolute, momentum, energy = data[10 + 4*j:14 + 4*j]
        require(abs(signed) <= absolute+1e-14 and min(momentum, energy) >= 0., "invalid flux errors")
        row.update(zip((method + "_" + k for k in FIELDS), (signed, absolute, momentum, energy)))
    for key, ref in (("mass", "native"), ("absolute", "native_abs")):
        check(worst, "joint " + key, row["native_" + key] - old[ref])
    return row


def decode(mode, seed, text, jump):
    tag = f"{mode}-{seed}"
    archive = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    records = list(content(text))
    retained = [line for line in records if not line.startswith("SUBCELL ")]
    earlier = list(content(archive))
    require(retained[:retained.index("ok")+1] == earlier[:earlier.index("ok")+1],
            "pressure archive or restart changed")
    old, checks = trajectory(mode, seed, archive, jump)
    extra = iter(line for line in records if line.startswith("SUBCELL "))
    stages = [record(extra, row, checks) for row in old]
    require(next(extra, None) is None, "additional record")
    return stages, checks


def compare(stages):
    for window, lo, hi in WINDOWS:
        sample = [r for r in stages if lo <= r["start"] < hi]
        require(sample and sample[-1]["stop"] >= hi-1e-12, "window incomplete")
        for zone in (*CLASSES, "all"):
            rows = sample if zone == "all" else pick(sample, zone=zone)
            info = dict(window=window, zone=zone, start=sample[0]["start"], stop=sample[-1]["stop"])
            info.update({k: sum(q[k] for q in rows) for k in COUNTS})
            weight = fsum(q["weight"] for q in rows)
            info.update(weight=weight, target=fsum(q["target"] for q in rows))
            for k in WEIGHTS[1:]:
                # These means apply to the full area only with complete support.
                supported = info["supported"] if k.startswith("area") else info["bracketed"]
                valid = supported == info["faces"] and weight > 0.
                info[k] = fsum(q[k] for q in rows) / weight if valid else None
            initial = fsum(r["native_mass"] for r in rows)
            absolute = fsum(r["native_absolute"] for r in rows)
            for method in METHODS:
                flux = {k: fsum(r[method+"_"+k] for r in rows) for k in FIELDS}
                net = 1 - abs(flux["mass"] / initial) if initial else None
                change = 1 - flux["absolute"] / absolute if absolute else None
                bad = info["invalid"] if method in ("balanced", "mixed") else 0
                flag = (method in CANDIDATES and bad == 0 and net is not None
                        and change is not None and min(net, change) >= .20)
                yield dict(info, method=method, **flux, net_reduction=net,
                           absolute_reduction=change, flagged=flag)


def verify():
    packets = receipts()
    controls = packets["controls"]
    jump = numbers(read(content(controls["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    observed = controls["observer"].splitlines()
    plain, traced = (digest(iter([next(l for l in observed if l.startswith(tag+" "))]), tag)
                     for tag in ("PLAIN", "TRACED"))
    require(plain == traced, "changed restart")
    data = {k: [] for k in ("cases", "stages", "windows", "eligibility")}
    for mode in MODES:
        for seed in SEEDS:
            case = dict(mode=mode, seed=seed)
            stages, checks = decode(mode, seed, packets["profiles"][f"{mode}-{seed}"], jump)
            data["cases"].append(dict(case, **checks))
            data["stages"].extend(dict(case, **r) for r in stages)
            windows = list(compare(stages))
            data["windows"].extend(dict(case, **r) for r in windows)
            for method in CANDIDATES:
                pooled = pick(windows, method=method, zone="all")
                flags = {r["window"]: r["flagged"] for r in pooled}
                data["eligibility"].append(dict(case, method=method, **flags,
                    eligible=flags["main"] and flags["wide"]))
    return data


def eligible(data):
    return [method for method in CANDIDATES
            if sum(q["eligible"] for q in pick(data["eligibility"], method=method))
            == len(MODES) * len(SEEDS)]


def report(data):
    cases = data["cases"]
    print("Matching steps", sum(r["steps"] for r in cases))
    print("Across all stages", *(f"{k} {sum(row[k] for row in data['stages'])}" for k in COUNTS))
    for k in cases[0]:
        if k not in ("mode", "seed"):
            take = min if k.endswith("_min") else max
            print(take.__name__, k, take(r[k] for r in cases))
    for window, _, _ in WINDOWS:
        for zone in (*CLASSES, "all"):
            rows = pick(data["windows"], window=window, zone=zone)
            for method in METHODS:
                selected = [q for q in pick(rows, method=method) if q["faces"]]
                passes = sum(q["flagged"] for q in selected) if method in CANDIDATES else "control"
                print(window, zone, method, passes, "of", len(selected))
                for mode in MODES:
                    part = pick(selected, mode=mode)
                    if part:
                        print(" ", mode, *(f"{mean(q[k] for q in part):+.8f}" for k in FIELDS))
    for mode in MODES:
        wide = pick(data["windows"], window="wide", zone="all", mode=mode, method="native")
        for key in WEIGHTS[1:]:
            scores = [r[key] for r in wide]
            print(mode, key, scores, "mean", mean(scores) if None not in scores else "unsupported")
    print("Eligible for short live comparison", eligible(data))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path)
    folder = parser.parse_args().csv
    data = verify()
    report(data)
    if folder:
        folder.mkdir(exist_ok=True, parents=True)
        for key, rows in data.items():
            with (folder / (key + ".csv")).open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
