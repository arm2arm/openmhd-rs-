"""Extract S9 velocity means from one independently reviewed B01 native/predictor pair."""
import argparse
from fractions import Fraction
import gzip
import json
from pathlib import Path

from archive import BUILDS
from origin import TICKS, audit, checkpoint, means
from replay import compare, require, sha
from review import find, prediction, snapshot, values


def extract(native, predictions, ticks):
    native.readline()
    native.readline()
    owners, _, volume, old, _, start = snapshot(native, 0)
    opening = means(volume.tolist(), old.tolist())
    header = find(native, b"CLOCK ")
    require(len(header) == 7 and list(map(int, header[1:3])) == [20, TICKS], "clock")
    t0, _, _, duration = values(header[3:])
    require(start == t0 and duration > 0, "window start")
    quantum = Fraction(duration)/TICKS
    rows = []
    for index, pair in enumerate(ticks, 1):
        first, last = pair[:2]
        row = find(native, b"EVENT_STEP ")
        require(len(row) == 16 and list(map(int, row[3:8])) == [len(ticks), 20, TICKS, first, last],
                "native event identity")
        before, after, dt, weight = values(row[12:16])
        require(dt == float((last-first)*quantum) and weight == .5*dt
                and before == float(Fraction(start)+first*quantum)
                and after == float(Fraction(start)+last*quantum), "native Heun stamps")
        ids, _, vol, accepted, _, time = snapshot(native, index, find(native, b"SNAPSHOT "))
        require(ids == owners and time == after, "same owners and new geometry")
        star = prediction(predictions, owners, index, first, last)
        endpoint = vol.tolist()
        rows.append([first, last, dt, opening, means(endpoint, star.tolist())])
        opening = means(endpoint, accepted.tolist())
    require(predictions.readline() == f"PREDICTORS_END {len(ticks)} {TICKS}\n".encode()
            and not predictions.read(1), "complete predictor stream")
    return rows, dict(start=start, duration=duration, ticks=TICKS)


def run(directory, packet, label, n, original, out):
    case = json.loads((packet/"cases.json").read_bytes())[label]
    require(case["window"] == n and sha((directory/"catalog.txt").read_bytes()) == case["catalog"],
            "registered catalog and window")
    recorded = json.loads(gzip.decompress((packet/(label+"-svd.json.gz")).read_bytes()))
    record = recorded["record"]
    require(record == json.loads((directory/"receipt.json").read_bytes())
            and record["matched"] is True and record["name"] == label
            and compare(directory, case, BUILDS["current"][4]) == record["hashes"], "original and migrated traces")
    ticks = [[r["first"], r["last"]] for r in recorded["intervals"]]
    require(len(ticks) == case["intervals"], "reviewed intervals")
    opening = (directory/"original.bin").read_bytes()
    terminal = original.read_bytes()
    a = checkpoint(opening, label, n-1, case["parent"])
    b = checkpoint(terminal, label, n, case["checkpoint"])
    with (directory/"native.raw").open("rb") as native, (directory/"predictors.txt").open("rb") as pred:
        rows, clock = extract(native, pred, ticks)
    result = audit(a, b, rows, clock, ticks)
    payload = dict(window=n, label=label, case=case, recorder=record["hashes"], rows=rows, clock=clock, result=result)
    out.mkdir(exist_ok=False)
    (out/"opening.bin").write_bytes(opening)
    (out/"terminal.bin").write_bytes(terminal)
    (out/"means.json.gz").write_bytes(gzip.compress(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False).encode(), mtime=0))
    print(label, n, result["intervals"], result["distinguishes"], max(x["ratio"] for x in result["axes"]))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("packet", type=Path)
    cli.add_argument("label")
    cli.add_argument("n", type=int)
    cli.add_argument("original", type=Path)
    cli.add_argument("out", type=Path)
    run(**vars(cli.parse_args()))
