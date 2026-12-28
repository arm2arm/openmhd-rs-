#!/usr/bin/env python3
"""Check the attainable energy savings on the eight original face-work trajectories."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import deficit
from deficit import HERE, LIMIT, require, streams, verify
from seam import evaluate

PREVIOUS = "8fef9a6ce45d3c62f0896c01002b785185c614fc7f4d9546a46063a38f6980ff"
CONTROL = "47c87788cce97b049cfb898b46faaf55de87c5fc634d5f5d100107ea61105524"
COLUMNS = ("a", "b", "capacity", "margin", "factor", "error", "verdict")


def summarize(values, previous):
    require(len(values) == len(previous) == 32, "capacity step count")
    verdicts, margins, errors = [], [], []
    for row, original in zip(values, previous):
        a, b, capacity, margin, factor, error, actual = row
        target = original[deficit.FIELDS.index("deficit")]
        require(a >= 0 and b >= 0 and 2*b <= a+LIMIT and capacity == a-b
                and target > 0 and abs(capacity-target-margin) < LIMIT, "kinetic bound")
        if margin > LIMIT:
            require(0 < factor <= 1 and abs(factor*(a-b*factor)-target) < LIMIT
                    and 0 <= error < LIMIT, "constructive witness")
            errors.append(error)
            verdict = "feasible"
        else:
            require(factor is None and error is None, "invalid witness")
            verdict = "excluded" if margin < -LIMIT else "unresolved"
        require(actual == verdict, "capacity verdict")
        verdicts.append(verdict)
        margins.append(margin)
    return dict(counts=dict(Counter(verdicts)), min_margin=min(margins), max_margin=max(margins),
                excluded_steps=[j+1 for j, v in enumerate(verdicts) if v == "excluded"],
                max_witness_error=max(errors, default=None))


def review(directory=None):
    scripts = [HERE/name for name in ("seam.py", "test_seam.py", "transport.py")]
    scripts.append(HERE.parent.parent/"check_surface.py")
    verify.control_packet(HERE/"seam-controls", CONTROL, {"cp28e": 4},
                          {p.name: sha256(p.read_bytes()).hexdigest() for p in scripts})
    deficit.review()
    previous = streams.pinned(HERE/"deficit.json", PREVIOUS)
    saved = None if directory else json.loads((HERE/"capacity.json").read_bytes())
    summary, values = {}, {}
    for key in streams.NAMES:
        if directory is not None:
            rows = streams.read(directory, key, evaluate)["steps"]
            values[key] = [[row[k] for k in COLUMNS] for row in rows]
        else:
            values[key] = saved["values"][key]
        summary[key] = summarize(values[key], previous["values"][key])
    report = dict(controls=CONTROL, previous=PREVIOUS, columns=list(COLUMNS), values=values, summary=summary)
    if saved is not None:
        require(report == saved, "archived kinetic capacity")
        return summary
    return report


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("native", type=Path, nargs="?")
    try:
        print(json.dumps(review(cli.parse_args().native), sort_keys=True, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        cli.exit(2, f"invalid seam bound: {error}\n")
