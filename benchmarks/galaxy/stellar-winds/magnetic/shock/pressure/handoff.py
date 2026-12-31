"""Replay the accepted pressure ledger and the fixed-trajectory flux comparisons."""
import argparse
import csv
from math import fsum
from pathlib import Path
from statistics import mean

from pressure import MODES, SEEDS, prior, receipts, require
from sides import CLASSES, WINDOWS, decode, pick
from mass import ENDS, check, content, digest, numbers, read, verify_jump

MOMENTS = ("opening", "prediction", "slope", "update", "exact", "mean", "face", "patch")
CHANGES = ("accepted", "undo_prediction", "between", "refresh", "jump")
METHODS = ("no_time", "no_space", "exact_center", "exact_ratio")


def record(lines, archived, worst):
    i, j, k, n, *values = read(lines, "PRESSURE", 38)
    require((int(i), int(j), int(k), int(n)) ==
            (archived["step"], ENDS.index(archived["end"]), CLASSES.index(archived["zone"]),
             archived["faces"]), "pressure order or geometry")
    weight, *data = numbers(values)
    require(weight == archived["weight"], "pressure weight")
    require(weight > 0. or not any(data), "nonzero empty bin")
    row = {k: archived[k] for k in ("step", "end", "zone", "start", "stop", "faces",
                                    "weight", "target", "native", "native_abs")}
    for label, value in zip(("matching", "closure", "flux"), data[18:21]):
        check(worst, "pressure " + label, value)
    for method, signed, absolute, skipped in zip(METHODS, data[21:25], data[25:29], data[29:]):
        require(abs(signed) <= absolute + 1e-14 and skipped.is_integer()
                and 0 <= skipped <= row["faces"], "invalid error or skipped count")
        row.update({method: signed, method + "_abs": absolute, method + "_skipped": int(skipped)})
    for name, value in zip((*MOMENTS, *CHANGES, *(k + "_abs" for k in CHANGES)), data[:18]):
        row[name] = value / weight if weight else None
    if weight:
        for name in CHANGES:
            require(abs(row[name]) <= row[name + "_abs"] + 1e-13, "absolute contribution")
        check(worst, "pressure sum", row["opening"] + row["prediction"] + row["slope"] - row["face"])
        check(worst, "pressure reference",
              row["face"] - row["patch"] - archived["inner_p_sum"] / weight)
        if row["end"] == "old":
            require(row["prediction"] == row["update"] == 0., "old stage change")
            check(worst, "old temporal replay", row["no_time"] - row["native"])
            check(worst, "old absolute replay", row["no_time_abs"] - row["native_abs"])
        if row["end"] == "new" or not row["step"]:
            require(not any(row[k + "_abs"] for k in CHANGES), "out-of-order handoff")
    row.update(center_error=None, mixing=None, geometry=None)
    if weight:
        row.update(center_error=row["opening"] + row["prediction"] - row["exact"],
                   mixing=row["exact"] - row["mean"], geometry=row["mean"] - row["patch"])
        require(row["mixing"] >= -1e-10, "negative unresolved energy")
        parts = ("center_error", "mixing", "geometry", "slope")
        check(worst, "face split", fsum(row[k] for k in parts) - row["face"] + row["patch"])
    return row


def join(previous, row, worst):
    require(previous["step"] + 1 == row["step"] and previous["end"] == "new"
            and previous["faces"] == row["faces"], "unmatched stages")
    check(worst, "time match", previous["stop"] - row["start"])
    if not row["faces"]:
        return
    for name in ("exact", "mean", "patch"):
        check(worst, "geometry match", previous[name] - row[name])
    expected = (previous["update"], -previous["prediction"],
                row["opening"] - previous["opening"] - previous["update"],
                row["slope"] - previous["slope"], row["face"] - previous["face"])
    for key, value in zip(CHANGES, expected):
        check(worst, "handoff terms", row[key] - value)
    check(worst, "handoff sum", fsum(row[k] for k in CHANGES[:-1]) - row["jump"])


def trajectory(mode, seed, text, jump):
    tag = f"{mode}-{seed}"
    archive = prior.packet("profiles", tag, dict(prior.commands("profiles"))[tag])
    records = list(content(text))
    retained = [line for line in records if not line.startswith("PRESSURE ")]
    earlier = list(content(archive))
    require(retained[:retained.index("ok")+1] == earlier[:earlier.index("ok")+1],
            "prior face records or restart differ")
    archived, steps, worst = decode(mode, seed, archive, jump)
    lines = iter(line for line in records if line.startswith("PRESSURE "))
    last = {}
    stages = []
    for old in archived:
        row = record(lines, old, worst)
        if row["end"] == "new":
            last[row["zone"]] = row
        elif row["step"]:
            join(last.pop(row["zone"]), row, worst)
        stages.append(row)
    require(next(lines, None) is None and len(last) == 3, "missing or extra record")
    return stages, dict(steps=len(steps), **worst)


def handoffs(stages):
    for row in pick(stages, end="old", zone="upstream"):
        if not row["step"] or not row["faces"]:
            continue
        # Compare absolute contributions before summing over the face population.
        scale = fsum(row[k + "_abs"] for k in CHANGES[:-1])
        dominant = [k for k in CHANGES[:-1] if row[k] * row["jump"] > 0
                    and row[k + "_abs"] > .5 * scale]
        require(len(dominant) <= 1, "two majorities")
        yield dict(step=row["step"], travel=row["start"], faces=row["faces"],
                   **{k: row[k] for k in CHANGES}, absolute_total=scale,
                   accepted_share=row["accepted_abs"] / scale if scale else None,
                   dominant=next(iter(dominant), "none"))


def events(stages):
    upstream = [q for q in pick(stages, zone="upstream") if q["start"] < .55]
    first = ("first_old", "first_new", "next_old")
    points = list(zip(first, upstream[:3]))
    reversed_stage = next((q for q in upstream if q["target"] > 0 > q["target"] + q["native"]), None)
    if reversed_stage is not None:
        points.append(("reversal", reversed_stage))
    for label, row in points:
        result = dict(event=label, step=row["step"], end=row["end"],
                      travel=row["start"] if row["end"] == "old" else row["stop"],
                      **{k: row[k] for k in (*MOMENTS, "center_error", "mixing", "geometry", "target")})
        for method in ("native", *METHODS):
            result[method] = row["target"] + row[method]
        yield result


def pressure_means(stages):
    """Describe the pressure split over each registered time and face selection."""
    for window, lo, hi in WINDOWS:
        sample = [r for r in stages if lo <= r["start"] < hi and r["faces"]]
        for zone in (*CLASSES, "all"):
            rows = sample if zone == "all" else pick(sample, zone=zone)
            if not rows:
                continue
            weight = fsum(r["weight"] for r in rows)
            means = {k: fsum(r[k] * r["weight"] for r in rows) / weight
                     for k in ("center_error", "mixing", "geometry", "slope", "face", "patch")}
            yield dict(window=window, zone=zone, weight=weight, **means)


def compare(stages):
    for window, lo, hi in WINDOWS:
        sample = [r for r in stages if lo <= r["start"] < hi]
        require(sample and sample[-1]["stop"] >= hi-1e-12, "incomplete window")
        for zone in (*CLASSES, "all"):
            rows = sample if zone == "all" else pick(sample, zone=zone)
            count = sum(r["faces"] for r in rows)
            if not count:
                continue
            native = fsum(r["native"] for r in rows)
            absolute = fsum(r["native_abs"] for r in rows)
            for method in METHODS:
                skipped = sum(r[method + "_skipped"] for r in rows)
                signed = fsum(r[method] for r in rows)
                total = fsum(r[method + "_abs"] for r in rows)
                net = 1 - abs(signed/native) if native else None
                change = 1 - total/absolute if absolute else None
                passed = (not skipped and net is not None and change is not None
                          and min(net, change) >= .20)
                yield dict(window=window, zone=zone, method=method, faces=count, skipped=skipped,
                           native=native, native_abs=absolute, signed=signed, absolute=total,
                           net_reduction=net, absolute_reduction=change, flagged=passed)


def verify():
    packets = receipts()
    controls = packets["controls"]
    jump = numbers(read(content(controls["jump"]), "JUMP", 3))
    verify_jump(jump, 0.)
    observed = controls["observer"].splitlines()
    plain, traced = (digest(iter([next(l for l in observed if l.startswith(tag+" "))]), tag)
                     for tag in ("PLAIN", "TRACED"))
    require(plain == traced, "changed restart")
    data = {k: [] for k in ("cases", "stages", "handoffs", "events", "windows", "screens")}
    for mode in MODES:
        for seed in SEEDS:
            case = dict(mode=mode, seed=seed)
            stages, checks = trajectory(mode, seed, packets["profiles"][f"{mode}-{seed}"], jump)
            data["cases"].append(dict(case, **checks))
            data["stages"].extend(dict(case, **r) for r in stages)
            for name, values in (("handoffs", handoffs(stages)), ("events", events(stages)),
                                 ("windows", pressure_means(stages)), ("screens", compare(stages))):
                data[name].extend(dict(case, **r) for r in values)
    return data


def report(data):
    cases = data["cases"]
    print("Matching steps", sum(r["steps"] for r in cases),
          "faces", sum(r["faces"] for r in data["stages"]),
          "paired faces", sum(r["faces"] for r in data["stages"] if r["end"] == "old" and r["step"]))
    for key in cases[0]:
        if key not in ("mode", "seed"):
            take = min if key.endswith("_min") else max
            print(take.__name__, key, take(r[key] for r in cases))
    for r in pick(data["handoffs"], step=1):
        print(r["mode"], r["seed"], r["dominant"], *[f"{r[k]:+.7f}" for k in (*CHANGES, "accepted_share")])
    for mode in MODES:
        main = pick(data["windows"], mode=mode, window="main", zone="upstream")
        print(mode, "main upstream", *(f"{k} {mean(r[k] for r in main):+.6f}"
              for k in ("center_error", "mixing", "geometry", "slope", "face", "patch")))
        for event in ("first_new", "next_old", "reversal"):
            rows = pick(data["events"], mode=mode, event=event)
            if rows:
                print(mode, event, len(rows), *(f"{k} {mean(r[k] for r in rows):+.6f}"
                      for k in list(rows[0])[6:]))
            else:
                print(mode, event, "absent")
    for window, _, _ in WINDOWS:
        for zone in (*CLASSES, "all"):
            samples = pick(data["screens"], window=window, zone=zone)
            if not samples:
                continue
            for method in METHODS:
                rows = pick(samples, method=method)
                print(window, zone, method, "passed", sum(r["flagged"] for r in rows),
                      "of", len(rows), "skips", sum(r["skipped"] for r in rows))
                for mode in MODES:
                    group = pick(rows, mode=mode)
                    if group:
                        print(" ", mode, *(f"{mean(r[k] for r in group):+.7f}"
                              for k in ("native", "native_abs", "signed", "absolute")))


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
