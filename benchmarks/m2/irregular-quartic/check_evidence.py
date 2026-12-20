"""Replay decisions from the two receipts without NumPy, Rust or fitting."""

from hashlib import sha256
import json
import math
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RECEIPTS = {
    8: "8b86547fa4a21b0eb3f41eedc7c396a85febcf0593c2ad5d1278d3d2e9974e5e",
    16: "1b31fd3cb84edf91bf8ec3054f40ba45d51fd4a78ed133e9330e563f1d221fca",
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def check(n, previous):
    raw = (ROOT / f"n{n}.json").read_bytes()
    require(sha256(raw).hexdigest() == RECEIPTS[n], "original receipt digest")
    record = json.loads(raw)
    require(record["n"] == n and record["cells"] == n**3
            and record["coarse_sha256"] == previous and record["whole_cf_space"] is False
            and 0 < record["periodic_faces"] < record["faces"], "resolution or coarse receipt")
    for name in ("PROTOCOL.md", "moments.py", "support.rs", "audit.py"):
        require(sha256((ROOT / name).read_bytes()).hexdigest() == record["sources"][name], name)
    stats = record["stats"]
    for name, row in stats.items():
        require(0 <= row["minimum"] <= row["median"] <= row["maximum"] < math.inf
                and all(0 <= row[k] < record["faces"] for k in ("minimum_face", "maximum_face")), name)
    decisions = {key: stats[key]["maximum"] <= 1e-12 for key in
                 ("preservation", "quadrature", "constant", "reversed_row", "paired_exchange",
                  "application_roundoff")}
    decisions.update(rank=stats["samples"]["minimum"] > 35
                     and min(stats[k]["minimum"] for k in ("pivot_ratio", "singular_ratio")) >= 1e-10,
                     condition=stats["condition"]["maximum"] <= 1e8,
                     cubic_moment_error=stats["cubic_moment_error"]["maximum"] <= 1e-10,
                     quartic_moment_error=stats["quartic_moment_error"]["maximum"] <= 1e-10)
    require(decisions == record["checks"] and record["passed"] is True and all(decisions.values()),
            "reported decisions")
    print(n, record["faces"], "faces passed")
    return sha256(raw).hexdigest()


if __name__ == "__main__":
    check(16, check(8, None))
