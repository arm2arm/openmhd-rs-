"""Identify the periodic keys that vanish, appear or return at exact alignment."""
import argparse
import json
from math import fsum
from pathlib import Path

from geometry import CONTACT, endpoints
from transfer import LEVELS, METHODS, budget, gather, require, sources, split, unpack


def check_keys(lines, index, level):
    first = index*(4//level)
    last = first+4//level
    before, after = endpoints(first), endpoints(last)
    aligned = endpoints(CONTACT) if first < CONTACT < last else before
    surviving = before & after
    classes = {"persistent": aligned, "retired": before-after,
               "born": after-before, "returning": surviving-aligned}
    require(aligned <= surviving, "unexpected contact graph")
    found = set()
    for line in lines[28:]:
        words = line.split()
        key = tuple(map(int, words[1:6]))
        require(key in (before | after) and key not in found, "incorrect periodic image")
        expected = (key in before, key in after, key in after-aligned, key in before-aligned)
        require(tuple(map(int, words[7:11])) == expected, "wrong face transitions")
        found.add(key)
    require(found == before | after, "missing periodic key")
    return classes


def classify(text, method, level):
    parent, samples, _ = budget.catalogue(method, level)
    _, blocks = split(text, method, level)
    rows = iter(sources()[0][f"{method}-{level}"].splitlines())
    prior = budget.prior_rows()
    audit = budget.Audit()
    at = None
    for i, block in enumerate(blocks):
        classes = check_keys(block, i, level)
        _, faces, _, _, record = unpack(block, i, level, parent["histories"][-1])
        a, b = samples[2*i:2*i+2]
        qa = budget.parse(rows, a["epoch"], prior)
        qb = budget.parse(rows, b["epoch"], prior)
        if not record["contact"]:
            continue
        require(at is None, "more than one contact")
        at = {tag: dict(keys=len(keys))
              for tag, keys in classes.items()}
        _, _, g0, d0 = audit.solve(a, qa, method)
        _, _, g1, d1 = audit.solve(b, qb, method)
        counts = {tuple(map(int, w[1:6])): int(w[6]) for w in (t.split() for t in block[28:])}
        for tag, keys in classes.items():
            at[tag]["posts"] = sum(counts[k] for k in keys)
        for label, field in (("gg", budget.average(g0, g1)), ("gd", budget.average(d0, d1))):
            psi = budget.average([gather(row, field) for row in qa["rows"]],
                                 [gather(row, field) for row in qb["rows"]])
            for tag, keys in classes.items():
                values = [faces[k][1][0]*(psi[k[1]]-psi[k[0]]) for k in sorted(keys)]
                at[tag][label] = fsum(values)
                at[tag][label+"_abs"] = fsum(map(abs, values))
    require(at is not None, "missing contact")
    return at


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--level", type=int, choices=LEVELS)
    args = parser.parse_args()
    output = {}
    for n in LEVELS if args.level is None else [args.level]:
        for method in METHODS:
            key = f"{method}-{n}"
            trace = (args.folder/f"live-flow-{key}.txt").read_text(encoding="ascii")
            output[key] = classify(trace, method, n)
    print(json.dumps(output, sort_keys=True, allow_nan=False))
