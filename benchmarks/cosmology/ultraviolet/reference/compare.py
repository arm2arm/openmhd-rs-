"""Read only derived, public, manufactured histories and compare them."""
import json
from math import fsum, isfinite, log2
from pathlib import Path
import sys

from reference import (HE, NAMES, NH, balance, dense, need, radiation, state)

MODES = ("test", "zero")
STEPS = (512, 1024, 2048, 4096, 8192)


def read(body, n):
    lines = body.splitlines()
    need(len(lines) == 43 and lines[0].startswith("fixture C3UV1 synthetic-v1 "), "fixture")
    _, count, residual, width, cooled, heated = lines[-1].split()
    need(lines[-1].startswith("end ") and int(count) == n, "step count")
    rows = []
    for line in lines[1:-1]:
        name, *numbers = line.split()
        need(name == "row" and len(numbers) == len(NAMES)+1, "row")
        rows.append(dict(zip(("q", *NAMES), map(float, numbers))))
    ledger = dict(residual=float(residual), limit=float(width), cooled=float(cooled),
                  heated=float(heated))
    need(all(isfinite(v) and v >= 0 for v in ledger.values()) and ledger["residual"] <= 1e-10
         and ledger["limit"] <= 2e-13, "transfer or clock limit")
    last = rows[-1]
    scale = max(rows[0]["u"], ledger["cooled"]+ledger["heated"])
    need(max(abs(last["photo"]-ledger["heated"]),
             abs(last["atomic"]+last["cmb"]-ledger["cooled"])) <= scale*1e-10, "transfer")
    return dict(rows=rows, ledger=ledger, fixture=lines[0])


def audit(rows, mode):
    need(len(rows) == 41 and mode in MODES, "clock length or model")
    start = rows[0]["u"]
    maxima = dict(closure=0., nuclear=0., charge=0., instantaneous=0.)
    for i, row in enumerate(rows):
        need(set(row) == {"q", *NAMES} and row["q"] == 1.25-i/32, "clock")
        need(all(isfinite(v) and v >= 0 for v in row.values()) and
             min(row["temperature"], row["u"]) > 0, "positive")
        lit = mode == "test" and i > 8
        need((row["photo"] > 0) == lit, "photo epoch")
        if i:
            need(all(row[k] >= rows[i-1][k] for k in ("atomic", "cmb", "photo"))
                 and row["cmb"] > 0, "thermal terms")
        h = row["hi"]+row["hii"]
        he = row["hei"]+row["heii"]+row["heiii"]
        xe = row["hii"]+HE*(row["heii"]+2*row["heiii"])
        maxima["nuclear"] = max(maxima["nuclear"], abs(h-1), abs(he-1))
        maxima["charge"] = max(maxima["charge"], abs(xe-row["electron"]))
        terms = row["atomic"], -row["photo"], row["cmb"]
        closure = abs(fsum([row["u"], -start, *terms]))/max(start, fsum(map(abs, terms)))
        maxima["closure"] = max(maxima["closure"], closure)
        present = state(NH, radiation(row["q"], lit), u=row["u"])
        for j, k in enumerate(NAMES[:8]):
            factor = present[j] if j < 2 else 1
            maxima["instantaneous"] = max(maxima["instantaneous"], abs(row[k]-present[j])/factor)
    need(maxima["nuclear"] <= 1e-12 and maxima["charge"] <= 1e-12 and
         maxima["instantaneous"] <= 1e-10 and maxima["closure"] <= 1e-10, "balance")
    return maxima


def errors(a, b):
    maxima = {key: 0. for key in NAMES}
    for actual, expected in zip(a, b, strict=True):
        need(actual["q"] == expected["q"], "different epochs")
        for i, key in enumerate(NAMES):
            scale = expected[key] if i < 2 else 1
            if i >= 8:
                scale = max(b[0]["u"], abs(expected[key]))
            maxima[key] = max(maxima[key], abs(actual[key]-expected[key])/scale)
    return dict(state=max(maxima[k] for k in NAMES[:8]),
                integral=max(maxima[k] for k in NAMES[8:]), terms=maxima)


def reference(load):
    data = {}
    for mode in MODES:
        samples = []
        checks = []
        for n in (2048, 4096):
            case = json.loads(load(f"ref-{mode}-{n}"))
            need(case["mode"] == mode and case["steps"] == n, "reference identity")
            samples.append(case["rows"])
            checks.append(audit(case["rows"], mode))
        diff = errors(*samples)
        need(max(diff["state"], diff["integral"]) <= 1e-8, "reference refinement")
        data[mode] = dict(refinement=diff, checks=checks, rows=samples[1])
    need(data["test"]["rows"][:9] == data["zero"]["rows"][:9], "prehistory")
    return data


def dense_case(parts):
    names = ("q", "fixed", "recalibrated", "fixed_cold", "fixed_u", "fixed_ordinary",
             "recalibrated_cold", "recalibrated_u", "recalibrated_ordinary")
    need(len(parts) == len(names), "dense width")
    case = dict(zip(names, map(float, parts)))
    q = case["q"]
    need(q in [j/8 for j in range(9)], "dense epoch")
    expected = dense(q)
    diff = {k: abs(case[k]-v)/(1. if k.endswith("cold") else abs(v))
            for k, v in expected.items() if k != "q"}
    need(all(v <= 1e-9 for v in diff.values()), "dense comparison")
    need(abs(case["recalibrated_u"]-1) <= 1e-8, "continuity")
    return dict(measured=case, oracle=expected, errors=diff,
                fixed_continuous=abs(case["fixed_u"]-1) <= 1e-8)


def probe(body, key):
    lines = body.splitlines()
    need(len(lines) == 2 and lines[0].startswith("fixture C3UV1 synthetic-v1 "), "probe identity")
    kind, *parts = lines[1].split()
    need(kind == key, "probe kind")
    if kind == "dense":
        return dense_case(parts)
    if kind == "cold":
        q, t, actual = map(float, parts)
        rates = radiation(q, True)
        gas = state(NH, rates, temperature=10)
        expect = balance(NH, q, rates, gas)[2]
        error = abs(actual/expect-1)
        need(error <= 1e-12 and actual*(10-t) > 0, "CMB")
        return dict(q=q, background=t, signed_loss=actual, error=error)
    count, width, dex, error = map(float, parts)
    need(kind == "limit" and 0 < count < 5000 and 0 < width <= .005+2e-13
         and 0 < dex <= .01+2e-13 and 0 <= error <= 1e-12, "limit")
    return dict(steps=int(count), max_width=width, max_dex=dex, interpolation_error=error)


def score(load):
    data = reference(load)
    identities, prehistory = set(), {}
    for mode in MODES:
        result = data[mode]
        cases = {}
        for n in STEPS:
            case = read(load(f"rust-{mode}-{n}"), n)
            need(case["rows"][:9] == prehistory.setdefault(n, case["rows"][:9]), "dark mismatch")
            identities.add(case["fixture"])
            cases[n] = dict(checks=audit(case["rows"], mode), ledger=case["ledger"],
                            errors=errors(case["rows"], result["rows"]))
            if n == STEPS[-1]:
                result["measured"] = case["rows"]
        result["levels"] = cases
        for key in ("state", "integral"):
            a, b, c = [cases[n]["errors"][key] for n in STEPS[-3:]]
            slope = None if a == b == c == 0 else .5*log2(a/c)
            result[key] = dict(slope=slope, finest=c,
                               passed=c <= .001 and (slope is None or slope >= .9))
    need(len(identities) == 1, "mixed radiation sources")
    controls = {}
    for key in ("limit", "cold-4", "cold-6", *(f"dense-{j}" for j in range(9))):
        body = load(key)
        need(body.splitlines()[0] in identities, "mixed controls")
        controls[key] = probe(body, key.split("-")[0])
        if key != "limit":
            qa = controls[key].get("measured", controls[key])["q"]
            need(qa == int(key[-1])/8, "wrong control")
    return dict(histories=data, probes=controls, fixture=next(iter(identities)),
                passed=all(v[k]["passed"] for v in data.values() for k in ("state", "integral")))


if __name__ == "__main__":
    def load(name):
        return Path(name+".txt").read_text()
    if sys.argv[1] == "reference":
        out = reference(load)
    elif sys.argv[1] == "score":
        out = score(load)
    else:
        out = probe(sys.stdin.read(), sys.argv[1])
    print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False))
