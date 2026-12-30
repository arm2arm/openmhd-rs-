"""Projection costs on the slowest MACRO rank of each verified #553 profile."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "profile"))
from capture import sha
from records import MACRO, STEPS, log, require
from reduce import read, reduce


def normalized(trace, windows):
    times, peaks, peers, calls = trace
    iterations = sum(peaks[w, "iterations"] for w in windows if w in STEPS)
    require(iterations > 0, "missing projection iterations")
    seconds, count, sent, received = (Counter() for _ in range(4))
    for (w, stage, caller), ns in times.items():
        if w in windows:
            key = stage if caller == "-" else f"{stage}/{caller}"
            seconds[key] += ns / 1e9
            count[key] += calls[w, stage, caller]
    for (w, kind, caller, _), (_, _, tx, rx) in peers.items():
        if w in windows:
            key = f"{kind}/{caller}"
            sent[key] += tx
            received[key] += rx

    def rates(table):
        return {key: value / iterations for key, value in sorted(table.items())}

    return dict(iterations=iterations, exclusive_seconds=rates(seconds),
                calls=rates(count), sent_bytes=rates(sent), received_bytes=rates(received))


def report(root, revision, parity):
    # First require the complete protocol including peer balance, placement,
    # checkpoints and the A/B science comparison. Never select by solve time.
    campaign = reduce(root, revision, parity)
    for layout, data in campaign["layouts"].items():
        n, size = map(int, layout.split("-"))
        for pair in data["runs"]:
            run = pair["B"]
            rank = run["stages"]["macro"]["total"]["slowest_rank"]
            folder = root / layout / str(run["pair"]) / "B"
            raw = (folder / f"{rank}.log").read_bytes()
            require(sha(raw) == read(folder / f"{rank}.json")["log"], "changed rank log")
            _, _, trace = log(raw.decode(), n, rank, size, True)
            yield dict(layout=layout, pair=run["pair"], rank=rank,
                       warmup=n != 16 and run["pair"] == 0,
                       macro=normalized(trace, MACRO),
                       steps=[normalized(trace, [w]) for w in STEPS])


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("parity", "campaign"):
        sys.exit("parity|campaign ROOT PROFILE_SHA")
    records = report(Path(sys.argv[2]), sys.argv[3], sys.argv[1] == "parity")
    print(json.dumps(list(records), indent=2, allow_nan=False))
