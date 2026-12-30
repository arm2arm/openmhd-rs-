"""Measure the short-pair drift before the closing joint kick."""

import json
import math
from pathlib import Path
import re

from compare import audit, require

HERE = Path(__file__).resolve().parent
PARTS = dict(dark=[0, 1, 2], stars=[3, 4], sink=[5], all=range(6))
SCHEDULE = {1: (1., [6]), 8: (0.00032, [0, 2, 1, 3]),
            16: (0.00008, [0, 0, 2, 1, 3]), 32: (0.00002, [0, 0, 0, 2, 1, 3])}


def read():
    records = json.loads((HERE / "arcs.json").read_bytes())
    require(len(records) == 7 and len({r["inputs"]["solver"] for r in records.values()}) == 1,
            "workflow set")
    points = {}
    for i, n in enumerate((0, 1, 8, 16, 32, 512, 1024)):
        name = f"arc30a504c1f3-c{i}"
        r = records[name]
        text = audit(r, name)
        require(r["source"].startswith("a504c1f37") and (r["cpu"], r["memory"]) == (1, "3Gi"),
                "source or resources")
        case = {0: "periodic_dark_stellar_sink_pairs_follow_faster_partner", 1: "arc_shared"}
        test = "cosmic::particle_clock::tests::" + case.get(n, ("arc_" if n < 512 else "direct_") + str(n))
        require(r["args"] == ["timeout", "420", "./solver", "--exact", test, "--nocapture"] and
                f"test {test} ... " in text and "test result: ok. 1 passed; 0 failed" in text, "test")
        if not n:
            old = json.loads((HERE / "controls.json").read_bytes())["s30jt556ae86edirect-c0"]
            require(old["progress"].split(" ... ")[1].splitlines()[0] ==
                    text.split(" ... ")[1].splitlines()[0], "original control changed")
            continue
        if n in SCHEDULE:
            eta, size, bins = re.search(r"GRAVITY (\S+) (\d+) (\[.*?\])", text).groups()
            require(int(size) == n and (float(eta), json.loads(bins)) == SCHEDULE[n], "bin schedule")
        else:
            require(f"REFERENCE {n}\n" in text, "reference clock")
        lines = re.findall(r"^ORBIT (\d+) (\[.*?\]) (\[.*?\])$", text, flags=re.MULTILINE)
        require([int(i) for i, _, _ in lines] == list(range(6)), "missing orbit")
        points[n] = [(json.loads(x), json.loads(u)) for _, x, u in lines]
        for x, u in points[n]:
            require(len(x) == len(u) == 3 and all(0 <= v < 50. for v in x)
                    and all(map(math.isfinite, u)), "orbit")
    return points


def errors(a, b):
    result = {}
    for kind, indices in PARTS.items():
        def delta(column):
            for i in indices:
                for x, y in zip(a[i][column], b[i][column], strict=True):
                    yield abs(x-y) if column else abs(math.remainder(x-y, 50.))
        result[kind] = dict(x=max(delta(0)), u=max(delta(1)))
    return result


def report():
    p = read()
    change = errors(p[1], p[32])
    comparison = {}
    verdict = {}
    for ref in (512, 1024):
        e = {n: errors(p[n], p[ref]) for n in SCHEDULE}
        ratios = {k: [e[n]["all"][k] / e[2*n]["all"][k] for n in (8, 16)] for k in ("x", "u")}
        comparison[str(ref)] = dict(errors={str(n): v for n, v in e.items()}, ratios=ratios)
        verdict[str(ref)] = all(min(ratios[k]) > 3. and e[32]["all"][k] < e[1]["all"][k]
                                for k in ratios)
    gap = errors(p[512], p[1024])
    fraction = {k: gap["all"][k] / comparison["1024"]["errors"]["32"]["all"][k] for k in ("x", "u")}
    verdict["reference"] = max(fraction.values()) < .01
    verdict["resolved"] = min(change[k]["x"] for k in ("stars", "sink")) > 50.e-11
    return dict(reference_gap=gap, relative_to_finest=fraction, shared_vs_32=change,
                comparison=comparison, checks=verdict, passed=all(verdict.values()))


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
