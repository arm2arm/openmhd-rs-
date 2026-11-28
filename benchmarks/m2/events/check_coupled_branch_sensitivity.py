"""Check that a single corrupted measurement in the original physical prefix is rejected."""

import argparse
import gzip
import io
import json
import math
import struct
from pathlib import Path

import review_coupled_branch as review


# The relative indices refer to the native wire format in examples/support/event_branch.rs.
CASES = {
    "clock": ("INTERVAL", 9, "actual physical times and weights"),
    "cloud": ("CELL", 6, "frozen periodic cloud"),
    "material": ("CELL", 29, "per-owner gas or induction-target reconstruction"),
    "physical": ("FACE", 54, "physical and geometric face contributions"),
    "coverage": ("COVERAGE", 2, "actual physical coverage"),
}


def change_one(raw, name):
    tag, column, _ = CASES[name]
    lines = raw.splitlines(keepends=True)
    for i, line in enumerate(lines):
        words = line.decode("ascii").split()
        if words[0] != tag or (tag == "FACE" and words[3] == words[4]):
            continue
        original = words[column]
        if name == "coverage":
            changed = str(int(original) + 1)
        else:
            value = review.num(original)
            if name in ("clock", "cloud"):
                value = math.nextafter(value, math.inf)
            else:
                value += 1.0
            changed = struct.pack(">d", value).hex()
        review.need(changed != original and line.endswith(b"\n"), "unchanged sensitivity input")
        words[column] = changed
        lines[i] = (" ".join(words) + "\n").encode("ascii")
        return b"".join(lines), dict(line=i + 1, original=original, replacement=changed)
    raise ValueError("missing measurement for " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selector", choices=sorted(CASES))
    name = parser.parse_args().selector
    pins = json.loads(Path("origins.json").read_bytes())
    raw = gzip.decompress(Path("native.gz").read_bytes())
    literal = Path("literal.json").read_bytes()
    review.need(
        review.sha(raw) == pins["stdout"] and review.sha(literal) == pins["literal"],
        "original physical observations",
    )
    checked = review.inspect(io.BytesIO(raw), json.loads(literal), pins)
    review.need(checked["intervals"] == 1, "one measured positive interval")
    changed, location = change_one(raw, name)
    expected = CASES[name][2]
    try:
        review.inspect(io.BytesIO(changed), json.loads(literal), pins)
    except ValueError as exc:
        if str(exc) != expected:
            raise
    else:
        raise ValueError("corrupted " + name + " passed review")
    result = dict(
        selector=name,
        rejection=expected,
        edit=location,
        original=pins["stdout"],
        modified=review.sha(changed),
        candidate=pins["candidate"],
    )
    Path("sensitivity.json").write_text(json.dumps(result, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
