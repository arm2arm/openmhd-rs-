"""Check the frozen pair-work record and an independently repeated analysis."""
import hashlib
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parents[4]/"tests/reference/m4_face_work/02dcb5ae18/pair.json"


def compare(actual, expected):
    if type(actual) is not type(expected):
        raise ValueError("record type")
    if isinstance(expected, dict):
        if set(actual) != set(expected):
            raise ValueError("fields")
        for key in expected:
            compare(actual[key], expected[key])
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError("length")
        for a, b in zip(actual, expected):
            compare(a, b)
    elif isinstance(expected, float):
        if not math.isclose(actual, expected, abs_tol=1e-10, rel_tol=0.):
            raise ValueError("numerical comparison")
    elif actual != expected:
        raise ValueError("identity or decision")


def main():
    archived = REFERENCE.read_bytes()
    if hashlib.sha256(archived).hexdigest() != "38ef13b45c28afad54a544f05a91ec7d9fab3fa67b9749fcfcfa2545cd0ac254":
        raise ValueError("pair-work evidence changed")
    old = json.loads(archived)
    for name, key in (("PAIR_PLAN.md", "plan"), ("pair_work.py", "reader")):
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest() != old[key]:
            raise ValueError(name)
    current = json.loads(Path(sys.argv[1]).read_bytes())
    compare(current, old)
    for law in ("volume", "centroid"):
        for platform in ("reana", "slurm"):
            rows = current[law][platform]
            for r in rows:
                compare(r["original"], r["kick"]+r["gas"]+r["reciprocal_difference"]+r["phase"])
                compare(r["projected"], r["original"]-r["reciprocal_difference"])
                if not (abs(r["projected"]) < abs(r["original"])
                        and r["projected_l1"] < r["original_l1"]
                        and 0 <= r["impulse_change"] <= 1e-10):
                    raise ValueError("reciprocal control")
            before = sum(r["original"] for r in rows)
            after = sum(r["projected"] for r in rows)
            print(law, platform, f"{before:+.8g} to {after:+.8g}")


if __name__ == "__main__":
    main()
