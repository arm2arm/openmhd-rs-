#!/usr/bin/env python3
"""Cross-check stage attribution with the original stress means. Preserve the physical verdict."""
import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import zlib

import stages as s


def unique(pairs):
    obj = dict(pairs)
    s.require(len(obj) == len(pairs), "duplicate JSON key")
    return obj


def load(path):
    raw = path.read_bytes()
    return json.loads(raw, object_pairs_hook=unique), sha256(raw).hexdigest()


def history(lines, key, case, binary):
    """Bind the unmasked checkpoint records and the unit integrals to the report."""
    gas, cap = s.CASES[key]
    s.require(next(lines, "") == f"SHEET_CADENCE_V1 {gas} axis {cap} 18 {binary}\n", key)
    columns = next(lines, "").split()
    gravity = columns.index("gravity_balance")
    work, balances, checkpoints = [], [], []
    for line in lines:
        if line.startswith("ROW "):
            fields = line.split()
            t = float(fields[1])
            if t.is_integer():
                s.require(t == len(balances), key+" unit boundary")
                balances.append(float(fields[gravity]))
                if t:
                    row = next(lines, "").split()
                    first = work[-1]["last_step"]+1 if work else 1
                    s.require(row[:4] == ["WORK", str(int(t)), str(first), fields[2]]
                              and len(row) == len(s.FIELDS)+4, key+" native work")
                    work.append(dict(unit=int(t), first_step=first, last_step=int(fields[2]),
                                     **dict(zip(s.FIELDS, map(float, row[4:])))))
                    if int(t) % 6 == 0:
                        s.require(next(lines, "") == "CELLS 16384\n" and
                                  all(next(lines, "").startswith("CELL ") for _ in range(128**2)),
                                  key+" checkpoint cells")
                        match = re.fullmatch(r"CHECKPOINT ([0-9a-f]{64})\n", next(lines, ""))
                        s.require(match, key+" checkpoint epoch")
                        checkpoints.append(match[1])
        elif line.startswith("COMPLETE"):
            s.require(len(checkpoints) == len(set(checkpoints)) == 3
                      and checkpoints == case["checkpoints"]
                      and line == f"COMPLETE {checkpoints[-1]}\n" and next(lines, None) is None,
                      key+" distinct checkpoints or completion")
            s.require(len(work) == 18 and work == case["work"] and case["steps"] == work[-1]["last_step"],
                      key+" reported work")
            return work, balances
        else:
            s.require(not line.startswith(("WORK", "CELL", "CHECKPOINT")), key+" extra record")
    raise ValueError(key+" missing completion")


def contribution(work, gravity_change, old, sample):
    """All comparisons use integrated energy per area. Report magnitudes in cooling units."""
    width = len(work)
    loss = old["cooling"]*width

    def integral(k):
        return math.fsum(row[k] for row in work)

    adv, pressure, high = map(integral, ("trace_adv", "trace_pressure", "riemann"))
    terms = dict(advection=adv-integral("reynolds"), pressure=pressure, riemann=high-adv-pressure,
                 blend=integral("face")-high, gravity_balance=gravity_change)
    for k in ("reynolds", "viscous", "gravity"):
        terms[k+"_sampling"] = integral(k)-1.5*width*old[k]
    rates, ratios = sample["signed_rates"], sample["over_cooling"]
    s.require(loss > 0 and terms.keys() == rates.keys() == ratios.keys(), "contribution inventory")
    for k, value in terms.items():
        s.close(value, width*rates[k], k+" rate")
        s.close(value, loss*ratios[k], k+" normalized")
    for k in ("storage", "cooling", "shear_power", "residual"):
        s.close(width*sample[k], width*old[k], k)
    residual = old["residual"]*width
    s.close(math.fsum(terms.values()), residual, "independent closure")
    s.require(sample["residual_over_cooling"] == old["residual_over_cooling"]
              and sample["original_passed"] is old["passed"]
              and old["passed"] is (abs(old["residual"]) < .1*old["cooling"]), "original energy decision")
    # One-sided cancellation counts a matched positive and negative pair only once.
    positive = math.fsum(v for v in ratios.values() if v > 0)
    negative = math.fsum(v for v in ratios.values() if v < 0)
    largest = max(ratios, key=lambda k: abs(ratios[k]))
    return dict(passed=old["passed"], residual=old["residual_over_cooling"],
                largest=largest, signed=ratios[largest], positive=positive, negative=negative,
                cancelled=min(positive, -negative), gross=positive-negative)


def review(path):
    rows = path.parent/"rows"
    data, digest = load(path)
    meta, manifest = load(rows/"provenance.json")
    old, source = load(s.OLD/"through-18.json")
    binary = s.inventory(meta, (p.name for p in rows.glob("*.txt.gz")))
    s.require(source == s.REPORTS[18] == data["original"]["reports_sha256"]["18"]
              and manifest == data["manifest_sha256"] and data["binary"] == binary
              and data["revision"] == meta["revision"] and data["accounting_verified"] is True
              and data["physical_passed"] is old["passed"] is False
              and data["cases"].keys() == data["inputs"].keys() == s.CASES.keys(), "report identity")
    failures, changes, checkpoints = {}, {}, {}
    counts = {k: Counter() for k in ("interval", "eos", "cap", "history", "kind")}
    for key, (gas, cap) in s.CASES.items():
        case, job = data["cases"][key], meta["runs"][key]
        s.require(data["inputs"][key] == {k: job[k] for k in ("archived_sha256", "output_sha256")},
                  key+" input digests")
        lines = s.packet((rows/(key+".txt.gz")).read_bytes(), job, binary, key)
        work, balances = history(lines, key, case, binary)
        checkpoints[key] = case["checkpoints"]
        prior = old["cases"][key]["windows"]
        s.require(case["windows"].keys() == prior.keys(), key+" window inventory")
        for span, window in case["windows"].items():
            label = key+"/"+span
            a, b = map(int, span.split("-"))
            ref = prior[span]
            s.require(window["samples"].keys() == ref["samples"].keys()
                      and window["passed"] is ref["passed"], label+" original decision")
            part = {r: contribution(work[a:b], balances[b]-balances[a], ref["samples"][r], sample)
                    for r, sample in window["samples"].items()}
            lo, hi = part["32"], part["64"]
            changes[label] = dict(delta=hi["residual"]-lo["residual"],
                                  decision_changed=hi["passed"] != lo["passed"],
                                  largest_changed=hi["largest"] != lo["largest"])
            if not ref["passed"]:
                kind = "unit" if b-a == 1 else "segment" if b-a == 6 else "prefix"
                for k, value in dict(interval=span, eos=gas, cap=str(cap), history=key, kind=kind).items():
                    counts[k][value] += 1
                failures[label] = dict(samples=part, **changes[label])
    s.require(sorted(failures) == data["failed_windows"] == old["failed_windows"]
              and len(failures) == data["failed_count"] and len(changes) == data["windows"],
              "failed decision inventory")
    peak = max(changes, key=lambda k: abs(changes[k]["delta"]))
    counts["largest_by_rate"] = {r: Counter(w["samples"][r]["largest"] for w in failures.values())
                                 for r in ("16", "32", "64")}
    sensitivity = dict(windows=len(changes), peak_window=peak, peak_signed_delta=changes[peak]["delta"],
                       **{k: sorted(w for w, v in changes.items() if v[k])
                          for k in ("decision_changed", "largest_changed")})
    return dict(results_sha256=digest, original_sha256=source, checkpoints=checkpoints,
                physical_passed=False, failed_count=len(failures), counts=counts,
                failed_windows_over_cooling=failures, sensitivity_64_minus_32=sensitivity)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(review(args.results), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, EOFError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, zlib.error) as exc:
        parser.exit(2, f"invalid stage attribution: {exc}\n")
