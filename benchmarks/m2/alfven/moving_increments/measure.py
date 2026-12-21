"""Collect optional W40 projected stages and replay six portable interval budgets."""
import argparse
import cmath
import gzip
import json
import math
from pathlib import Path

import numpy as np

from projection import (Frame, HERE, LOCAL_LIMIT, SOURCES, TERMS, allocate, contributions,
                        error, interval, read, require, signed_sum, words)
from advective_archive import ARCHIVE, BINARY, LABELS, ORIGINS, review
from check_advective import moved, read_stage
from origin import TICKS, checkpoint, means
from origin_archive import SIZE
from read_donor import inputs
from replay import compare, sha
from review import find, prediction, snapshot, values
from scalar import LIMIT, POTENTIAL


def origin_data(label):
    history = json.loads(gzip.decompress((ORIGINS/f"{label}.json.gz").read_bytes()))[-1]
    packet = gzip.decompress((ORIGINS/f"{label}.bin.gz").read_bytes())
    case = history["case"]
    start = checkpoint(packet[-2*SIZE:-SIZE], label, 39, case["parent"])
    end = checkpoint(packet[-SIZE:], label, 40, case["checkpoint"])
    return history, start, end


def endpoint(native, index, label):
    """Use the existing inventory checks and also retain each exported point target."""
    reference = []

    class Reader:
        def readline(self):
            line = native.readline()
            if line.startswith(b"CELL "):
                reference.append(values(line.split()[34:37]))
            return line

    catalog, x, v, state, _, t = snapshot(Reader(), index, find(native, b"SNAPSHOT "))
    return catalog, state, Frame(label, t, x, v, state, np.array(reference))


def collect(directory, label):
    reference, report, history, origin, catalog = inputs(directory, label)
    require(compare(directory, report["case"], BINARY) == report["hashes"], "native input hashes")
    info, start, end = origin_data(label)
    require(start[1] == origin and info["rows"] == history, "history identity")
    rows = []
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred, \
            (directory/"gauge.txt").open("rb") as rates:
        ids, old, frame = endpoint(native, 0, label)
        require(ids == [line.split()[1] for line in catalog.splitlines()[1:]]
                and start[0] == frame.time, "original owners and time")
        for i, (first, last, dt, initial, predicted) in enumerate(history, 1):
            event = find(native, b"EVENT_STEP ")
            require(len(event) == 16 and list(map(int, event[3:8])) == [len(history), 20, TICKS, first, last]
                    and values(event[12:16])[::2] == (frame.time, dt), "recorded interval")
            owners, accepted, new = endpoint(native, i, label)
            require(owners == ids and new.time == values(event[13:14])[0]
                    and values(event[15:16])[0] == .5*dt, "incoming owners and clock")
            star = prediction(pred, ids, i, first, last)
            require(initial == means(frame.volume.tolist(), old.tolist())
                    and predicted == means(new.volume.tolist(), star.tolist()), "accepted gas means")
            incoming = moved(origin, dt, initial[0])
            r0 = read_stage(rates, ids, i, "OLD", (first, last), dt, origin)
            rs = read_stage(rates, ids, i, "STAR", (first, last), dt, incoming)
            row = interval(frame, new, star[:, POTENTIAL], dt, r0, rs)
            contributions(row, dt)
            rows.append(dict(first=first, last=last, dt=dt, **row))
            frame, old = new, accepted
            origin = moved(origin, dt, [.5*(x+y) for x, y in zip(initial[0], predicted[0])])
        require(end == (frame.time, origin), "W40 terminal time and auxiliary origin")
        for stream, tag in ((pred, "PREDICTORS"), (rates, "GAUGE")):
            require(stream.readline() == f"{tag}_END {len(history)} {TICKS}\n".encode()
                    and not stream.read(1), "stage file ending")
    return dict(schema="b01-w40-projected-stages-v1", label=label, report=reference,
                job=report["job"], hashes=report["hashes"], gauge=report["gauge"], rows=rows)


def reduce_rows(rows, history, standing):
    require(len(rows) == len(history) > 0, "registered intervals")
    checks = {"rate": LIMIT, "predictor": LIMIT, "corrector": LIMIT, "omit": math.inf, "double": math.inf,
              "point": LOCAL_LIMIT, "constant": LOCAL_LIMIT, "identity": LOCAL_LIMIT, "independent": LOCAL_LIMIT}
    maxima = dict.fromkeys(checks, 0.)
    sensitive = dict(omit=0, double=0)
    start = previous = read(rows[0]["before"])
    largest = 0.
    changes, shares, stages = [], [], []
    for row, tick in zip(rows, history):
        require(type(row["first"]) is type(row["last"]) is int
                and [row[k] for k in ("first", "last", "dt")] == tick[:3], "interval clock")
        require(set(row["checks"]) == set(checks), "controls")
        for key, bound in checks.items():
            value = row["checks"][key]
            require(type(value) is float and math.isfinite(value) and 0 <= value <= bound, key)
            maxima[key] = max(maxima[key], value)
        for key in sensitive:
            sensitive[key] += int(row["checks"][key] > LIMIT)
        require(previous == read(row["before"]), "continuous projections")
        after = read(row["after"])
        pieces, signed_stages, peak = contributions(row, row["dt"])
        largest = max(largest, peak)
        omega = math.tau*math.sqrt(14.)*row["dt"]*(not standing)
        error(abs(read(row["mixed"][2])-read(row["mixed"][3])*cmath.exp(1j*omega)),
              "archived rotation", LOCAL_LIMIT)
        changes.append(pieces)
        stages.append(signed_stages)
        shares.append(allocate(previous, after, pieces))
        previous = after
    total = {k: signed_sum(item[k] for item in changes) for k in TERMS}
    direct = previous-start
    closure = error(abs(signed_sum(total.values())-direct), "window complex closure", LOCAL_LIMIT)
    stage_sums = {s: {k: words(signed_sum(item[s][k] for item in stages)) for k in SOURCES}
                  for s in ("old", "star")}
    budget = None
    if all(s is not None for s in shares):
        allocation = {k: [math.fsum(item[k][i] for item in shares) for i in range(2)] for k in TERMS}
        gain = abs(previous)-abs(start)
        phase = math.fsum(cmath.phase(read(r["after"])/read(r["before"])) for r in rows)
        error(abs(math.fsum(v[0] for v in allocation.values())-gain), "window gain", LOCAL_LIMIT)
        error(abs(math.fsum(v[1] for v in allocation.values())-phase), "window phase", LOCAL_LIMIT)
        error(abs(math.remainder(phase-cmath.phase(previous/start), math.tau)), "endpoint phase", LOCAL_LIMIT)
        budget = dict(gain=gain, phase=phase, contributions=allocation)
    return dict(intervals=len(rows), initial=words(start), final=words(previous), maxima=maxima,
                sensitive=sensitive, complex_closure=closure, peak_corrector=largest,
                stages=stage_sums, terms={k: words(z) for k, z in total.items()}, budget=budget)


def summarize(packet, label, reference):
    name = label+".json.gz"
    raw = (ARCHIVE/name).read_bytes()
    report = json.loads(gzip.decompress(raw))
    require(packet["label"] == label and packet["schema"] == "b01-w40-projected-stages-v1"
            and packet["report"] == sha(raw) == reference["files"][name]
            and all(packet[k] == report[k] for k in ("job", "hashes", "gauge")), "source identity")
    history, _, _ = origin_data(label)
    return reduce_rows(packet["rows"], history["rows"], label.startswith("standing"))


def replay(directory, reference, record):
    path = directory/"verification.json"
    files, frames = {}, {}
    for label in LABELS:
        name = label+".json.gz"
        data = (directory/name).read_bytes()
        files[name] = sha(data)
        frames[label] = summarize(json.loads(gzip.decompress(data)), label, reference)
    require(sum(v["intervals"] for v in frames.values()) == reference["intervals"] == 1540,
            "all six W40 paths")
    result = dict(schema="b01-w40-heun-attribution-v1", window=40,
                  advective=sha((ARCHIVE/"verification.json").read_bytes()), files=files, frames=frames)
    if record:
        with path.open("x") as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
    require(result == json.loads(path.read_bytes()), "changed interval attribution")
    for label, item in frames.items():
        print(label, item["intervals"], item["initial"], item["final"], item["budget"])
        print("controls", item["maxima"], item["sensitive"], item["peak_corrector"], item["complex_closure"])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path, default=HERE/"records", nargs="?")
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--collect", choices=LABELS)
    mode.add_argument("--record", action="store_true")
    cli.add_argument("--source", type=Path)
    args = cli.parse_args()
    require(bool(args.collect) == bool(args.source), "raw directory for collection only")
    ref = review(ARCHIVE)
    require(ref == json.loads((ARCHIVE/"verification.json").read_bytes()), "advective evidence")
    if args.collect:
        packet = collect(args.source, args.collect)
        encoded = json.dumps(packet, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        summarize(json.loads(encoded), args.collect, ref)
        with (args.directory/(args.collect+".json.gz")).open("xb") as writer:
            writer.write(gzip.compress(encoded, mtime=0))
        print("Verified", args.collect, len(packet["rows"]), "intervals.")
    else:
        replay(args.directory, ref, args.record)
