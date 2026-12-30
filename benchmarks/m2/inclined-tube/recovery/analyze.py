"""Audit shared accepted induction targets and both field-derived jump replays."""
import argparse
import json
import lzma
import math
from pathlib import Path
import re
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"face-replay"))
from measure import archived, flux_rows, frozen, inspect, require, sha

PIN = {
    "short-16.json": "a65996d24a9bd26cc80fd04a442724e6edd8884439b6e6bbc1a2819506087339",
    "axis/report.json": "26607a96024d7feacf215862d08aec18acaf4abde6d71273488fb4f0b30b4512",
}
REPEATS = ("jump", "transverse", "projected")
NEW = ("local", "global")
METRICS = ("energy", "axial")
ERRORS = ("raw_range", "first_fft", "second_fft", "second_actual", "fft_actual", "residual")
TERMS = ("face", "null", "longitudinal", "screen_first", "second", "screen_net")


def previous(name):
    data = (HERE.parent/"magnetic-traces"/name).read_bytes()
    require(sha(data) == PIN[name], "altered control")
    return json.loads(data)


def compare(states, printed):
    require(set(states) == {"drift", *REPEATS, *NEW} and
            all(r["t"] == 1/16 for r in states.values()), "inconsistent endpoints")
    table = {}
    for key in METRICS:
        x = {name: row[key] for name, row in states.items()}
        p = printed[key]
        lo, y, hi = (p[k] for k in ("lower", "estimate", "upper"))
        require(lo <= y <= hi and all(math.isfinite(a) for a in x.values()), "invalid sample")
        err = {name: abs(value-y) for name, value in x.items()}
        table[key] = dict(estimate=y, printed_interval=[lo, hi], absolute_gap=err,
                          inside=[k for k in x if lo <= x[k] <= hi],
                          improved=[k for k in x if err[k] < err["drift"]])
    table["improved_both"] = [p for p in NEW if all(p in table[k]["improved"] for k in METRICS)]
    return table


def read_log(log, stages, side=16):
    lines = log.splitlines()
    require(len(lines) == len(stages)+1, "recovery count")
    tag, n, null, cutoff, screen = lines[0].split()
    require(tag == "FROZEN_CURL_1" and int(n) == side and side in (16, 32) and
            0 < int(null) < 2*side**3 and
            all(0 < float(x) < math.inf for x in (cutoff, screen)), "symbol header")
    info = dict(null_modes=int(null), cutoff=float(cutoff), screen_over_volume=float(screen))
    fields, errors, digests = [], [], []
    for i, line in enumerate(lines[1:]):
        columns = line.split()
        require(len(columns) == 31 and int(columns[0]) == i+1, "recovery order")
        ids = columns[1:4]
        require(all(re.fullmatch(r"[a-f0-9]{64}", s) for s in ids), "field digest")
        digests.append(ids)
        v = list(map(float, columns[4:]))
        require(all(math.isfinite(x) and x >= 0. for x in v) and
                max(v[2:21:3]) <= 1e-9*frozen.SCALE and max(v[21:26]) <= 1e-10
                and v[26] <= 1e-9, "recovery bounds")
        target, raw, final = stages[i]
        require(v[:3] == target and v[3:6] == raw and v[18:21] == final, "changed target or curl")
        fields.append([v[j:j+3] for j in (0, 6, 9, 12, 18)])
        errors.append(v[21:])
    info["max_error"] = dict(zip(ERRORS, map(max, zip(*errors))))
    info["digest_sequence"] = dict(zip(("target", "raw", "accepted"),
                                       (sha("".join(c).encode()) for c in zip(*digests))))
    info["last"] = digests[-1]
    return info, fields


def ledger(frames, seed, fields):
    result = {}
    for j, k in enumerate(METRICS):
        start = prev = 1. if j == 0 else 0.
        scale = seed if j == 0 else math.sqrt(seed)
        terms = []
        for row in fields:
            t, n, p, a, b = [v[j]/scale for v in row]
            terms.append((t-prev, n-t, p-n, a-p, b-a, b-p))
            prev = b
        sums = list(map(math.fsum, zip(*terms)))
        old = frames[-1][k+"_changes"]
        errors = [abs(prev-frames[-1][k]), abs(sums[0]-old["face"]),
                  abs(math.fsum(sums[1:5])-old["recovery"]),
                  abs(math.fsum(sums[3:5])-sums[5]),
                  abs(start+math.fsum(sums[:5])-frames[-1][k])]
        require(max(errors) <= 1e-10, "recovery closure")
        result[k] = dict(zip(TERMS, sums), recovery=old["recovery"], closure=max(errors))
    return result


def audit(folder, seed, frames, side=16):
    def data(name):
        return lzma.decompress((folder/name).read_bytes())
    cells = frozen.stage_records(data("stages.txt.xz").decode(), 4*side)
    faces = flux_rows(data("flux.txt.xz").decode(), 8*side)
    accepted = [(v[3:6], v[6:9], x[6:9]) for (_, j, x), (_, v) in zip(cells, faces) if j == 1]
    packed = (folder/"recovery.txt.xz").read_bytes()
    record, fields = read_log(lzma.decompress(packed).decode(), accepted, side)
    buf = data("pairs.bin.xz")[-208*2*side**3:]
    field = b"".join(v for v, in struct.iter_unpack("<160x24s24x", buf))
    require(sha(field) == record["last"][2], "accepted field archive")
    record["changes"] = ledger(frames, seed, fields)
    return sha(packed), record


def analyze(root):
    key = "short-16"
    old = previous("short-16.json")
    axis = previous("axis/report.json")
    baseline = archived("weights/report.json")["groups"][key]["reference"]
    frames, checks, recovery = {}, {}, {}
    for part in REPEATS + NEW:
        trial, reference, shadow, _, _ = inspect(root, key, part)
        require(reference == old["frames"]["drift"], "changed Drift trajectory")
        if part in REPEATS:
            pin = old if part == "jump" else axis
            require(trial["files"] == pin["runs"][part]["files"]
                    and shadow == pin["frames"][part], "changed replay")
        frames["drift"] = reference
        frames[part] = shadow
        digest, result = audit(root/f"{key}-{part}", baseline["initial_b2"], shadow)
        trial["files"]["recovery.txt.xz"] = digest
        checks[part], recovery[part] = trial, result
    symbols = {(r["null_modes"], r["cutoff"], r["screen_over_volume"]) for r in recovery.values()}
    require(len(symbols) == 1, "changed symbol")
    endpoints = {k: v[-1] for k, v in frames.items()}
    comparison = compare(endpoints, baseline["frames"][-1]["published"])
    return dict(case=key, comparison=comparison, frames=frames, runs=checks, recovery=recovery)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    print(json.dumps(analyze(parser.parse_args().root), indent=2, allow_nan=False, sort_keys=True))
