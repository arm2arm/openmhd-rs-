"""Audit one immutable native observer stream before fitting it. No solver run."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

import balance
from piece import TOL, check, save
from replay import measure


def restore(tag, n, rate):
    record = json.loads(Path("receipts.json").read_bytes())["runs"][tag]
    summary = Path("original.json").read_bytes()
    check(sha256(summary).hexdigest() == record["outputs"][tag+".json"], "summary digest")
    source = json.loads(summary)
    audit = source["audit"]
    check(source["tag"] == tag and audit["original_pairs"] == 33 and audit["matched_steps"] == 8*rate
          and audit["common_frames"] == 1+2*(256//n), "native audit")
    packed = Path("history.gz").read_bytes()
    check(sha256(packed).hexdigest()+"  observed.txt.gz" in record["receipt"], "observer archive")
    raw = gzip.decompress(packed)
    check(sha256(raw).hexdigest() == audit["observed_sha256"], "raw frames")
    lines = iter(raw.decode("ascii").splitlines())
    first, last = n*rate//2, n*rate//2+8*rate
    check((audit["start"], audit["end"]) == (first, last), "window")
    reference = balance.state(balance.initial(n))["energy"]
    frames = {}
    previous = None
    peak = 0.
    for j in range(first, last+1):
        if j != first:
            verb, index, *parts = next(lines).split()
            check((verb, index) == ("STEP", str(j)) and len(parts) == len(balance.FIELDS), "step")
            data = dict(zip(balance.FIELDS, map(float, parts)))
            balance.limits(data, reference)
        check(next(lines) == f"FRAME {j}", "frame")
        cells = []
        for i in range(n):
            key, index, x, q, e = next(lines).split()
            check(key == "CELL" and index == str(i), "cell order")
            cells.append((float(x), float(q), float(e)))
        frames[j] = cells
        here = balance.state(cells)
        peak = max(peak, abs(here["momentum"]), abs(here["energy"]-reference))
        check(peak <= 1e-11, "native frame balance")
        if previous is not None:
            pair = balance.pair(frames[j-1], cells, 1/(8*n*rate), strain=True)
            for original, fields in ((here, balance.SNAPSHOT), (pair, balance.PAIRED)):
                for name in fields:
                    tol = 1e-15 if name == "max_work" else 1e-13
                    check(abs(original[name]-data[name]) <= tol, f"step {j} measured {name}")
            check(abs(here["entropy"]-previous["entropy"]-pair["predicted_entropy_change"]) <= 1e-10,
                  "integrated entropy")
            check(abs((here["kinetic"]-previous["kinetic"])+(here["internal"]-previous["internal"]))
                  <= TOL, "energy exchange")
        previous = here
    check(next(lines, None) is None and len(frames) == audit["frame_count"], "observer inventory")
    proof = dict(source=record["name"], digest=audit["observed_sha256"], count=len(frames),
                 pairs=len(frames)-1, balance=peak)
    return frames, source["scores"], proof


def main(tag):
    _, size, cadence = tag.split("-")
    n, rate = int(size), int(cadence)
    frames, baseline, proof = restore(tag, n, rate)
    print("MATCH", tag, proof, flush=True)
    scores, trace = measure(n, rate, frames, baseline)
    save("trace.json", trace)
    save("summary.json", dict(tag=tag, audit=proof, scores=scores))


if __name__ == "__main__":
    main(sys.argv[1])
