"""Audit the recorded W1 failure, including both signed-integral attempts."""
import argparse
import json
import math
from pathlib import Path

from archive import DEFAULT, TOL
from chain import LABELS
from early import manifest
from initial_review import measure_frame
from replay import require, sha


ROOT = DEFAULT.parent/"b01-start-w1-20261215"
ORDER = ("standing-0", "travelling-0", "standing-1", "travelling-1", "standing-2", "travelling-2")
# Distinct frozen submissions. Each control must stand on its own six frames.
ATTEMPTS = (("original", 3549, {"travelling-0"}), ("reread", 3563, set(LABELS)-{"travelling-0"}))


def integral(result, label, decision, method):
    require(result["label"] == label and result["job"] == decision["scalar"]["job"]
            and result["hashes"] == decision["recorder"] and result["method"] == method
            and result["local"] == decision["scalar"][method] and result["diagnostic_only"] is True
            and result["steps"] == 256 and result["owners"] == 512 and result["tolerance"] == TOL,
            "integral and local inputs")
    values = result["cumulative"]
    maxima = values["maxima"]
    require(set(maxima) == {"full", "omit_divergence", "omit_damping"}
            and all(type(x) is float and math.isfinite(x) and x >= 0 for x in maxima.values()),
            "finite integrated errors")
    controls = {k: maxima[k] > TOL for k in ("omit_divergence", "omit_damping")}
    require(values["full_within_limit"] is (maxima["full"] <= TOL)
            and values["distinguishes"] == controls, "integral classification")
    return values


def measure(root):
    cases, frames = manifest()
    require(set(ORDER) == set(LABELS) and json.loads((root/"cases.json").read_bytes()) == cases[1],
            "six registered starts")
    metadata = json.loads((root/"attempts.json").read_bytes())
    require(set(metadata) == {key for key, _, _ in ATTEMPTS}
            and all(set(rows) == set(LABELS) for rows in metadata.values()), "attempt inventory")
    records, pins = {}, {}
    for i, label in enumerate(ORDER):
        row, _ = measure_frame(root, label, 1, cases[1][label], frames[label], None)
        require(row["scalar"]["job"] == str(3533+i), "recorder job")
        for method in ("svd", "ordered"):
            local = row["scalar"][method]
            require(local["distinguishes"]["omit_divergence"] is True
                    and local["distinguishes"]["omit_damping"] is False, "unexpected W1 control outcome")
        row.update(passed=False, reason="insensitive to missing damping", audit=3541+i, attempts={})
        for key, first, exact in ATTEMPTS:
            receipt = metadata[key][label]
            matched = label in exact
            require(receipt == dict(job=first+i, exact_svd=matched,
                                    status="complete" if matched else "new local residuals"),
                    "missing failed or successful attempt")
            item = row["attempts"][key] = dict(receipt)
            for method in ("svd", "ordered"):
                name = f"{key}/{label}-{method}.json"
                path = root/name
                if method == "svd" and not matched:
                    require(not path.exists(), "unverified SVD result")
                    continue
                raw = path.read_bytes()
                pins[name] = sha(raw)
                item[method] = integral(json.loads(raw), label, row, method)
        require(row["attempts"]["original"]["ordered"] == row["attempts"]["reread"]["ordered"],
                "different fixed-order integral")
        records[label] = row
    return dict(schema="b01-strict-start-control-v1", first=1, through=1, passed=False, full_period=False,
                reason="insensitive to missing damping", frames=records, interval_limit=TOL,
                attempts_digest=sha((root/"attempts.json").read_bytes()), integral_files=pins,
                intervals=sum(row["scalar"]["svd"]["intervals"] for row in records.values()),
                signed_attempts={key: dict(exact_svd=len(exact), ordered=len(records),
                                           complete=len(exact) == len(records)) for key, _, exact in ATTEMPTS})


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", nargs="?", type=Path, default=ROOT)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = measure(args.root)
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    file = args.root/"verification.json"
    if args.record:
        with file.open("xb") as f:
            f.write(raw)
    require(file.read_bytes() == raw, "recorded failure changed")
    print("Reproduced W1 local damping sensitivity failure on all six frames", result["signed_attempts"])
