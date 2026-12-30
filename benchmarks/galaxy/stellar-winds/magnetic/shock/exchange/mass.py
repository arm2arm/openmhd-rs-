"""Close all flux ledgers and apply the fixed window comparison to downloaded rows."""
import argparse
import csv
from itertools import accumulate
from math import fsum
from pathlib import Path
from statistics import mean

from exchange import MODES, SEEDS, prior, receipts, require
from snapshots import (H, N, check, content, digest, numbers, profile as baseline,
                       read, step, verify_jump)

METHODS = ("native", "riemann", "center", "both", "ideal")
WINDOWS = (("before", 0., .30), ("primary", .30, .65), ("after", .65, 1.))
BINS = ("adjacent", "farther")
ENDS = ("old", "new")


def boundary(lines, index, end, zone, worst):
    i, j, k, count, *data = read(lines, "BOUNDARY", 21)
    require((int(i), int(j), int(k)) == (index, end, zone), "face order")
    count = int(count)
    require(count >= 0, "negative face count")
    target, slip, *flux = numbers(data)
    if count == 0:
        require(not any([target, slip, *flux]), "empty bin")
    if end == 0:
        check(worst, "old slip", slip)
    info = dict(end=ENDS[end], zone=BINS[zone], faces=count, target=target, slip=slip)
    for method, signed, absolute, deficit in zip(METHODS, flux[:5], flux[5:10], flux[10:]):
        require(abs(signed) <= absolute + 1e-14 and -absolute-1e-14 <= deficit <= 0.,
                "absolute errors")
        info.update({method: signed, method + "_abs": absolute, method + "_min": deficit})
    return info


def total(rows, key):
    return fsum(q[key] for q in rows)


def parse(mode, seed, text, jump):
    tag = f"original-{mode}-{seed}"
    archive = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    original = baseline("original", mode, seed, archive, jump)
    old_steps = [v for v in archive.splitlines() if v.startswith("STEP ")]
    lines = content(text)
    v, m, n, tile, *vals = read(lines, "START", 7)
    require((v, m, int(n), int(tile)) == ("original", mode, N, seed), "case identity")
    require(numbers(vals) == jump, "different jump")
    require(numbers(read(lines, "INITIAL", 8)) == original.geometry, "different geometry")
    require(digest(lines, "INPUT") == original.initial, "different initial restart")
    steps, stages, history, worst = [], [], [], {}
    source = next(lines)
    while source.startswith("BOUNDARY "):
        index = len(steps)
        face_rows = []
        for end in range(2):
            for zone in range(2):
                info = boundary(iter([source]), index, end, zone, worst)
                face_rows.append(info)
                source = next(lines)
        stages.extend(dict(step=index, **r) for r in face_rows)
        i, *data = read(iter([source]), "MASS", 6)
        require(int(i) == index, "step order")
        observed, reference, integration, clock, direct = numbers(data)
        check(worst, "group mass change", clock)
        check(worst, "HLLC replay", direct)
        check(worst, "integration", total(face_rows, "target")-reference-integration)
        check(worst, "exchange", total(face_rows, "native") + total(face_rows, "slip")
              + integration - (observed-reference))
        line = next(lines)
        require(line == old_steps[index], "archived step mismatch")
        saved = step(line, history, jump, worst)
        history.append(saved)
        identity = dict(step=index, start=float(line.split()[1])*jump[2]/H,
                        stop=saved["travel"], measured=observed, reference=reference,
                        error=observed-reference, integration=integration,
                        density=saved["bands"][.5]["density"], mae=saved["bands"][.5]["mae"])
        steps.append(dict(identity, **aggregate(face_rows)))
        source = next(lines)
    switch = digest(iter([source]), "SWITCH")
    previous, target, *checks = numbers(read(lines, "CHECK", 8))
    check(worst, "outer clock", float(switch[0]) - history[-1]["t"])
    require(previous < target <= float(switch[0]) and abs(target-H/jump[2]) < 1e-14, "end time")
    require(max(map(abs, checks[:3])) <= 1e-10 and min(checks[3:5]) > 0 and checks[5] == 0,
            "physical checks")
    require(next(lines) == "ok", "profile termination")
    for key, value in zip(("mass", "momentum", "energy", "rho_min", "p_min", "retries"), checks):
        worst[key] = abs(value)
    return stages, steps, worst


def aggregate(rows):
    info = dict(faces=sum(q["faces"] for q in rows))
    for k in ("target", "slip", *METHODS):
        info[k] = total(rows, k)
    for method in METHODS:
        info[method + "_abs"] = total(rows, method + "_abs")
        info[method + "_min"] = min(q[method + "_min"] for q in rows)
    return info


def summary(steps, stages, label, lo, hi):
    samples = [q for q in steps if lo <= q["start"] < hi]
    require(samples and samples[-1]["stop"] >= hi - 1e-12, "incomplete window")
    indices = {q["step"] for q in samples}
    faces = [q for q in stages if q["step"] in indices]
    row = dict(window=label, start=samples[0]["start"], stop=samples[-1]["stop"],
               steps=len(samples), **aggregate(faces))
    for name in ("measured", "reference", "error", "integration"):
        row[name] = total(samples, name)
    for tag, labels in (("zone", BINS), ("end", ENDS)):
        for name in labels:
            rows = [q for q in faces if q[tag] == name]
            row[name + "_faces"] = sum(q["faces"] for q in rows)
            for key in ("target", "slip", *METHODS):
                row[name + "_" + key] = total(rows, key)
    return row


def split(steps, stages, window):
    """Descriptive split only, using the observed trajectory for every method."""
    first = [q for q in steps if q["start"] < 1.]
    series = list(accumulate(q["error"] for q in first))
    low = series.index(min(series))
    left, right = first[low:low+2]
    require(.30 <= left["start"] < right["start"] < .65, "minimum outside primary window")
    pivot = right["start"]
    a = summary(steps, stages, "fall", .30, pivot)
    b = summary(steps, stages, "rise", pivot, .65)
    for k in window:
        if k not in ("window", "start", "stop") and not k.endswith("_min"):
            check({}, "split "+k, window[k] - (a[k]+b[k]))
    return [dict(row, minimum=series[low], travel=left["stop"]) for row in (a, b)]


def verify():
    packets = receipts()
    controls = packets["controls"]
    jump = numbers(read(content(controls["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    observed = controls["observer"].splitlines()
    plain, traced = (digest(iter([next(l for l in observed if l.startswith(tag+" "))]), tag)
                     for tag in ("PLAIN", "TRACED"))
    require(plain == traced, "observer changed restart")
    data = {k: [] for k in ("cases", "steps", "stages", "windows", "screens", "turn")}
    for mode in MODES:
        for seed in SEEDS:
            case = dict(mode=mode, seed=seed)
            stages, steps, checks = parse(mode, seed, packets["profiles"][f"{mode}-{seed}"], jump)
            data["cases"].append(dict(case, steps=len(steps), **checks))
            data["steps"].extend(dict(case, **q) for q in steps)
            data["stages"].extend(dict(case, **q) for q in stages)
            for label, lo, hi in WINDOWS:
                row = summary(steps, stages, label, lo, hi)
                data["windows"].append(dict(case, **row))
                if label != "primary":
                    continue
                data["turn"].extend(dict(case, **q) for q in split(steps, stages, row))
                require(row["native"] != 0. and row["native_abs"] > 0., "zero baseline")
                for method in METHODS[1:]:
                    gain = 1 - abs(row[method] / row["native"])
                    change = row[method + "_abs"] / row["native_abs"] - 1
                    passed = gain >= .20 and change <= 0
                    data["screens"].append(dict(case, method=method, reduction=gain,
                                                absolute_change=change, eligible=method != "ideal",
                                                passed=passed and method != "ideal"))
    return data


def report(data):
    cases = data["cases"]
    print("Matching gas steps", len(data["steps"]), "boundary evaluations",
          sum(q["faces"] for q in data["steps"]))
    for key in cases[0]:
        if key in ("mode", "seed"):
            continue
        take = min if key.endswith("_min") else max
        print("min" if take is min else "max", key, take(q[key] for q in cases))
    for mode in MODES:
        for label, _, _ in WINDOWS:
            windows = [q for q in data["windows"] if q["mode"] == mode and q["window"] == label]
            print(mode, label, "three-tile means")
            for key in ("start", "stop", "measured", "reference", "error", "integration",
                        "slip", "target", "old_native", "new_native", "adjacent_native",
                        "farther_native", "farther_faces", *METHODS, *(k + "_abs" for k in METHODS)):
                print(" ", key, f"{mean(q[key] for q in windows):+.8f}")
        for label in ("fall", "rise"):
            halves = [q for q in data["turn"] if q["mode"] == mode and q["window"] == label]
            print(mode, label, "descriptive split")
            for key in ("travel", "minimum", "measured", "reference", "error", "integration",
                        "slip", "target", "old_native", "new_native", "adjacent_native",
                        "farther_native", *METHODS, "native_abs"):
                print(" ", key, f"{mean(q[key] for q in halves):+.8f}")
        for method in METHODS[1:]:
            flags = [q for q in data["screens"] if q["mode"] == mode and q["method"] == method]
            outcome = "PASS" if all(q["passed"] for q in flags) else "FAIL"
            print(mode, method, outcome if method != "ideal" else "CONTROL",
                  "gain (%)", *(f'{100*q["reduction"]:+.3f}' for q in flags), "absolute change (%)",
                  *(f'{100*q["absolute_change"]:+.3f}' for q in flags))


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
