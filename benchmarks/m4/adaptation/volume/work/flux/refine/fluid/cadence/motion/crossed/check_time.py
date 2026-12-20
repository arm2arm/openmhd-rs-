"""Audit the fixed-cube temporal comparison using the Python standard library."""
import csv
import gzip
from hashlib import sha256
import json
from math import hypot, isclose, isfinite, log2
from pathlib import Path
import sys

from resolution import OPERATORS, SIDES, read_report, require, validate

BASE = Path(__file__).resolve().parents[11]/"tests/reference/m4_adaptation"


def same(x, y, label):
    require(isclose(x, y, rel_tol=1e-12, abs_tol=1e-13), label)


def validate_symbol(frame, n):
    s = frame["symbol"]
    bands = s["shells"]
    require(len(bands) == n//2+1 and all(isfinite(x) and x >= 0 for x in bands), "shells")
    same(hypot(*bands), s["rms"], "Parseval")
    same(s["rms"], frame["l2"][0], "cell RMS")
    same(s["rms"], frame["l2"][1], "face RMS")
    same(hypot(*bands[:3]), s["low"], "low modes")
    same(hypot(*bands[n//4:]), s["short"], "short modes")
    for key in ("field_error", "linear_error", "compatible_max"):
        require(0 <= s[key] <= 1e-12, key)


def validate_row(data, original, jobs):
    n, clock = data["side"], data["clock"]
    case = ("fixed", clock, "off")
    series = data["series"]
    require(set(series) == {"4", "8", "16"}, "three clocks")
    ref = original["4"]["-".join(case)][str(n)]
    for sub, report in series.items():
        validate(report, n, case, int(sub))
        ids = report["jobs"]
        require(len(ids) == (3 if sub == "4" else 2) and len(ids) == len(set(ids))
                and not jobs.intersection(ids), "unique jobs")
        jobs.update(ids)
        if sub == "4":
            require(list(map(str, (ids[0], ids[2]))) == ref["jobs"]
                    and report["trace"] == ref["trace"] and report["windows"] == ref["windows"],
                    "original trajectory")
        for i, frame in enumerate(report["frames"]):
            validate_symbol(frame, n)
            if sub == "4":
                require({k: v for k, v in frame.items() if k != "symbol"} == ref["frames"][i],
                        "original magnetic errors")
    changes = data["comparison"]
    require(len(changes) == 4, "four samples")
    for step, change in enumerate(changes, start=1):
        a, b, c = [series[str(s)]["frames"][step] for s in (4, 8, 16)]
        first, second = change["first"], change["second"]
        require(change["time"] == step/512 and change["induced"] > 0, "sample time")
        for left, right, diff in ((a, b, first), (b, c, second)):
            require(isfinite(diff["field"]) and diff["field"] > 0, "field difference")
            for j in range(len(OPERATORS)):
                x, y = left["l2"][j], right["l2"][j]
                require(abs(x-y)-1e-13 <= diff["div_rms"][j] <= x+y+1e-13,
                        "divergence triangle inequality")
                same(diff["peak_change"][j], right["div"][j]-left["div"][j], "peak shift")
        same(change["order"], log2(first["field"]/second["field"]), "temporal order")
        yield [n, clock, step/512, first["field"], second["field"], change["order"],
               change["induced"], *c["div"], c["symbol"]["rms"],
               c["symbol"]["low"], c["symbol"]["short"], *second["div_rms"]]


def reduce_all(data, original):
    require([(r["side"], r["clock"]) for r in data] ==
            [(n, clock) for n in SIDES for clock in ("fast", "mixed")], "case census")
    jobs = set()
    rows = [row for d in data for row in validate_row(d, original, jobs)]
    require(len(jobs) == 42, "30 fresh jobs plus 12 earlier controls")
    return rows


def load():
    raw = gzip.decompress((BASE/"a90db3a17b/times.json.gz").read_bytes())
    require(sha256(raw).hexdigest() == "691e58ace8182d63c9c872f4ed599a1736d739d37a1812a81cba8ee89e845142", "timing archive")
    return json.loads(raw), read_report(BASE/"c1011b8455/measurements.json.gz")


def write_csv(rows, stream):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["gas_side", "clock", "time", "rms_field_4_8", "rms_field_8_16",
                     "order", "rms_induced", *["max_"+k for k in OPERATORS],
                     "rms_linear", "rms_low", "rms_short", *["rms_difference_"+k for k in OPERATORS]])
    writer.writerows(rows)


if __name__ == "__main__":
    write_csv(reduce_all(*load()), sys.stdout)
