"""Audit REANA receipts and compare the joint clock and accretion runs."""
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
LIMIT = 1e-11
MASS_KG = 1.3271244e30 / 6.67430e-11 / 0.678
BASE = {"shared1", "shared4", "zero1", "zero4", "mixed1", "mixed4", "retry4"}
REPEAT = {"mixed1", "mixed4", "retry4"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def audit(r, name):
    lines = r["receipt"].splitlines()
    out = r["progress"]
    require(r["name"] == f"om26-{name}.1" and r["threads"] == 1, name)
    require(digest(out.encode()) == r["output_sha256"], name + " changed output")
    require(lines[-2:] == ["status 0", r["output_sha256"] + "  progress"], name + " status")
    for path, sha in r["inputs"].items():
        require(sha + "  " + path in lines, name + " input " + path)
    return out


def controls():
    tests = json.loads((HERE / "controls.json").read_bytes())
    count = Counter()
    seen = set()
    for name, r in tests.items():
        out = audit(r, name)
        src = r["source"][:8]
        test = r["args"][-2]
        require(src in name and (src, test) not in seen, "duplicate control")
        require(r["args"] == ["timeout", "420", "./solver", "--exact", test, "--nocapture"],
                "control arguments")
        require(r["cpu"] == 1 and r["memory"] == "3Gi", "control resources")
        require("test " + test + " ... " in out and "test result: ok. 1 passed; 0 failed" in out,
                name + " incomplete")
        seen.add((src, test))
        count[src] += 1
    require(count == {"2e7dd982": 18, "32c1cccf": 1, "d90ce33c": 16}, "control sources")
    return dict(count)


def load(filename, expected):
    receipts = json.loads((HERE / filename).read_bytes())
    require(set(receipts) == expected, filename + " workflow set")
    source = "3b82cb88c" if expected == BASE else "9503c795d"
    require(all(v["source"].startswith(source) for v in receipts.values()), "source revision")
    require(len({v["inputs"]["solver"] for v in receipts.values()}) == 1, "multiple binaries")
    cases = {}
    for case, r in receipts.items():
        ranks = int(case[-1])
        out = audit(r, "a30" + r["source"][:8] + case + "-box")
        require(r["cpu"] == ranks and r["memory"] == "8Gi", case + " resources")
        require(r["inputs"]["case.py"] == digest((HERE / "case.py").read_bytes()), "wrapper")
        require(r["args"] == ["timeout", "900", "python3", "-B", "case.py", case], "arguments")
        require(out.rstrip().endswith("verified " + case), case + " incomplete")
        done = re.findall(rf"COMPLETE mode=\w+ rank=(\d+) size={ranks} pid=(\d+)", out)
        require(sorted(int(i) for i, _ in done) == list(range(ranks)) and
                len({pid for _, pid in done}) == ranks, case + " processes")

        # MPICH can insert another rank's completion line in the middle
        # of a long rank-zero JSON line. Verify every marker above, then
        # remove exactly those lines before parsing the untouched bytes.
        data = re.sub(rf"COMPLETE mode=\w+ rank=\d+ size={ranks} pid=\d+\n", "", out)

        def records(label):
            rows = [json.loads(s[len(label)+1:]) for s in data.splitlines() if s.startswith(label + " ")]
            start = 0 if label == "BOX" else 1
            require([r["step"] for r in rows] == list(range(start, 4)), case + " " + label)
            return rows

        boxes, holes = records("BOX"), records("HOLE")
        bins = [] if case.startswith("shared") else records("BINS")
        require([b["a"] for b in boxes] == [0.01, 0.0101, 0.010101, 0.010102], case + " epochs")
        for b in bins:
            require(sum(b["population"]) == 4096, case + " particle count")
            if case.startswith("zero"):
                require(b["population"] == [4096] and b["intervals"] == 1, "coarse clock")
            else:
                require(sum(p > 0 for p in b["population"]) >= 2 and sum(b["kicks"][1:]) > 0
                        and b["intervals"] > 1, case + " fine kicks")
        cases[case] = boxes, holes, bins
    return cases


def compare(cases, reference, *, retry="mixed"):
    worst = {}

    def check(field, x, y, scale=None):
        norm = abs(y) if scale is None else scale
        e = abs(x - y)
        require(math.isfinite(x) and math.isfinite(y) and e <= LIMIT * norm,
                f"{case} {field} mismatch {x} vs {y}")
        worst[field] = max(worst.get(field, 0.), e / norm if norm else 0.)

    for case, (boxes, holes, bins) in cases.items():
        key = retry + "1" if case == "retry4" else case[:-1] + "1"
        ref, expected, clocks = reference[key]
        require(bins == clocks, case + " clock layout")
        enrichment = 0.
        for i, (box, base) in enumerate(zip(boxes, ref, strict=True)):
            require(len(box["hash"]) == 5 and len(box["budget"]) == 19 and
                    box["hash"] == base["hash"] and
                    box["stars"] == base["stars"], case + " fields")
            for column in ("energy", "inventory", "momentum"):
                for x, y in zip(box[column], base[column], strict=True):
                    check(column, x, y)
            for x, y in zip(box["momentum"], boxes[0]["momentum"], strict=True):
                check("momentum_drift", x, y)
            if not i:
                continue
            require(box["stars"] > boxes[i-1]["stars"] and box["budget"][15] > 0., "births")
            b = box["budget"]
            scale = base["a"] * base["energy"][3]
            bound = max(abs(scale), abs(scale - base["budget"][13]))
            for j, (x, y) in enumerate(zip(b, base["budget"], strict=True)):
                check("source", x, y, bound if j == 13 else None)
            h, hr = holes[i-1], expected[i-1]
            require(h["hash"] == hr["hash"] and h["state"] == hr["state"], case + " sink")
            for column in ("last", "total", "sample"):
                for x, y in zip(h[column], hr[column], strict=True):
                    check("sink", x, y)
            mass, metals, active = h["state"][:3]
            require(active == 0.0101 and metals > 0. and h["total"][0] == 0.002, "seed")
            check("sink_inventory", mass, 0.002 + h["total"][1])
            dm, heat = h["last"][1:3]
            if i == 1:
                require(h["sample"][0] >= 1.2 and dm == heat == 0., "activation")
            else:
                require(dm > 0. and heat > 0., "missing heat")
                check("accretion", dm, min(h["sample"][4:]) * b[0] / MASS_KG)
                check("feedback", heat, 0.005 * dm * 299792.458**2)
            gas, gas_z, stars, star_z = box["inventory"]
            enrichment += b[5]
            check("mass_drift", gas + stars + mass, boxes[0]["inventory"][0])
            check("metal_drift", gas_z + star_z + metals, boxes[0]["inventory"][1] + enrichment)
    require(cases["retry4"] == cases[retry + "4"], "retry")
    return worst


def report():
    cases = load("runs.json", BASE)
    for n in ("1", "4"):
        require(cases["shared"+n][:2] == cases["zero"+n][:2], "shared vs coarse")
    boxes, holes, bins = cases["mixed1"]
    shared, other, _ = cases["shared1"]
    require(all(b["hash"][1] != s["hash"][1] for b, s in zip(boxes[1:], shared[1:])),
            "no dark change")
    a, b = holes[0]["state"][3:6], other[0]["state"][3:6]
    separation = math.hypot(*(math.remainder(x-y, 50.) for x, y in zip(a, b)))
    repeated = load("repeat.json", REPEAT)
    changes = {}
    for key, (new_boxes, new_holes, new_bins) in repeated.items():
        old_boxes, old_holes, old_bins = cases[key]
        require(new_boxes == old_boxes and new_bins == old_bins, key + " repeat")
        changes[key] = []
        for new, old in zip(new_holes, old_holes, strict=True):
            require(new["sample"][1:] == old["sample"][1:] and
                    all(new[k] == old[k] for k in ("hash", "state", "last", "total")),
                    key + " changed sink")
            changes[key].append(new["sample"][0] - old["sample"][0])
    require(repeated["mixed1"][1] == repeated["mixed4"][1], "repeated sink values")
    return dict(max_relative=compare(cases, cases), tests=controls(),
                repeated_max_relative=compare(repeated, repeated),
                repeated_vs_original=compare(repeated, cases), host_changes=changes,
                bins=bins, seed_separation_mpc_h=separation,
                mixed_seed=a, shared_seed=b, stars=[r["stars"] for r in boxes[1:]],
                expected_sfr_msun_per_year=[r["budget"][15] for r in boxes[1:]],
                host=[h["sample"][0] for h in holes], mass=holes[-1]["state"][0],
                heat=holes[-1]["total"][2], accreted=holes[-1]["total"][1])


if __name__ == "__main__":
    print(json.dumps(report(), indent=2, sort_keys=True, allow_nan=False))
