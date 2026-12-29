#!/usr/bin/env python3
"""Rebuild the entropy bounds for the longest released pair, counting each frame once."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import relaxed
from relaxed import require


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"jump"))
import recheck


def review():
    rows = HERE/"rows"
    end = max(e for e in relaxed.ENDS if (HERE/f"through-{e}.json").is_file())
    body = (HERE/f"through-{end}.json").read_bytes()
    report = json.loads(body, object_pairs_hook=relaxed.c.unique)
    meta = json.loads((rows/"provenance.json").read_bytes(), object_pairs_hook=relaxed.c.unique)
    binary = relaxed.inventory(meta, (p.name for p in rows.glob("relaxed-*")), end)
    names = {relaxed.key(c, e) for c in relaxed.c.CLOCKS for e in relaxed.ENDS if e <= end}
    require(report["through"] == end and report["passed"] and report["binary"] == binary
            and report["revision"] == meta["revision"] and report["cases"].keys() == names,
            "unreleased comparison")
    cases = {}
    for clock in relaxed.c.CLOCKS:
        name = relaxed.key(clock, end)
        job, prior = meta["runs"][name], report["cases"][name]
        require(prior["passed"] and prior["balance"]["passed"] and prior["steps"] == end*clock//192
                and all(prior[k] == job[k] for k in ("output_sha256", "archived_sha256")), name+" receipt")
        raw = relaxed.packet((rows/(name+".txt.gz")).read_bytes(), job, binary, clock, end)
        cases[name] = recheck.measure(raw, prior, name, 64, clock, end)
    return dict(decision_sha256=sha256(body).hexdigest(), end=end, cases=cases)


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
