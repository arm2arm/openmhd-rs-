"""Verify the compact two-build evidence without rerunning the native wave."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re

from replay import BINARY, SOURCE, identity, require, sha

DEFAULT = (Path(__file__).resolve().parents[4] /
           "tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214")
CASES = "8e5d74c7e39ba40d68092d66c324ddaec88551825961c0f49590544389027d27"
BUILDS = {
    "reference": ("d956960aac2a017757c75a7fdd41a7df128b7018", 2444, 2458, 2475,
                  "682eedaf4d9b03fe58f56717c39298d78c01ae650632965192ec1706e3e8f499"),
    "current": ("b8b6fa6eaaa0aff79497945b629c28b523589f01", 2445, 2464, 2481,
                "7034584e9033399d59ffd414b7f84038d6d1d1c5bfb49a4d79d7b43065af4d6d"),
}
RECORDER = "dafd11c50fde32d9262c2c1ba9b12f80a0bf29cf"
TOL = 2e-13
CONTROLS = ("omit_divergence", "omit_damping", "freeze_source", "freeze_radius")
METRICS = ("predictor", "corrector", "phi_span", "volume_change", *CONTROLS)


def reduce_rows(rows, count):
    return _reduce(rows, count, False)


def reduce_start(rows, count):
    """The first old scalar is uniformly zero only at the catalogue start."""
    require(count == 256, "registered initial step count")
    return _reduce(rows, count, True)


def _reduce(rows, count, start):
    require(len(rows) == count > 0, "step count")
    tick = 0
    for row in rows:
        require(set(row) == {"first", "last", "lost", "gained", *METRICS}, "interval fields")
        require(all(type(row[k]) is int and row[k] >= 0
                    for k in ("first", "last", "lost", "gained"))
                and tick == row["first"] < row["last"] <= 1 << 20, "tick or face count")
        tick = row["last"]
        require(all(type(row[k]) is float and math.isfinite(row[k]) and row[k] >= 0
                    for k in METRICS), "invalid measurement")
        require(max(row["predictor"], row["corrector"]) <= TOL, "stage residual")
        if start and row["first"] == 0:
            require(row["phi_span"] == 0.0, "nonuniform initial scalar")
        else:
            require(row["phi_span"] > 0.0, "constant scalar")
    peaks = {k: max(r[k] for r in rows) for k in METRICS}
    require(tick == 1 << 20 and peaks["volume_change"] > 0, "window coverage or deformation")
    return dict(intervals=len(rows), maxima=peaks,
                distinguishes={k: peaks[k] > TOL for k in CONTROLS},
                changed_intervals=sum(r["lost"] + r["gained"] > 0 for r in rows),
                lost=sum(r["lost"] for r in rows), gained=sum(r["gained"] for r in rows))


def verify_run(packet, case, name, offset, build):
    _, _, run, _, binary = BUILDS[build]
    record = packet["record"]
    hashes = record["hashes"]
    require(record["name"] == name and record["matched"] is True
            and record["job"] == str(run + offset)
            and math.isfinite(record["seconds"]) and record["seconds"] > 0, "run identity")
    require(set(hashes) == {"binary", "fingerprint", "parent", "native", "checkpoint",
                            "predictors", "comparison_native", "comparison_checkpoint"}
            and all(re.fullmatch("[0-9a-f]{64}", s) for s in hashes.values())
            and hashes["binary"] == binary, "build or digest")
    require(all(hashes[k] != case[k] for k in ("parent", "native", "checkpoint"))
            and hashes["comparison_native"] == case["native"]
            and hashes["comparison_checkpoint"] == case["checkpoint"], "trajectory identity")
    return reduce_rows(packet["intervals"], case["intervals"])


def measure(root):
    data = (root / "cases.json").read_bytes()
    require(sha(data) == CASES, "original case pins")
    cases = json.loads(data)
    catalog = gzip.decompress((root / "catalog.txt.gz").read_bytes())
    frames = {}
    for offset, name in enumerate(f"{wave}-{b}" for b in range(3)
                                  for wave in ("standing", "travelling")):
        case = cases[name]
        parent = gzip.decompress((root / (name + ".bin.gz")).read_bytes())
        require(sha(parent) == case["parent"] and sha(catalog) == case["catalog"]
                and identity(parent) == (SOURCE, BINARY), "starting files")
        runs = {}
        for build, (_, _, _, review, _) in BUILDS.items():
            body = (root / build / (name + ".json.gz")).read_bytes()
            packet = json.loads(gzip.decompress(body))
            result = verify_run(packet, case, name, offset, build)
            if build == "reference":
                original, first = packet, result
            else:
                require(original["record"]["hashes"]["predictors"]
                        == packet["record"]["hashes"]["predictors"], "predictor stream changed")
                require(first == result, "different frame extrema, contacts or sensitivities")
                differences = []
                for i, (a, b) in enumerate(zip(original["intervals"], packet["intervals"]), 1):
                    for key in sorted(a):
                        if a[key] != b[key]:
                            require(key in ("predictor", "freeze_source"), "unexpected difference")
                            differences.append(dict(step=i, field=key, reference=a[key], current=b[key]))
            runs[build] = dict(sha256=sha(body), review_job=review + offset, **packet["record"])
        frames[name] = dict(runs=runs, differences=differences, **result)
    steps = sum(frame["intervals"] for frame in frames.values())
    changes = [r for frame in frames.values() for r in frame["differences"]]
    return dict(frames=frames, identical_fitted_residuals=not changes,
                changed_values=len(changes),
                peak_difference=max((abs(x["reference"] - x["current"]) for x in changes), default=0),
                builds=BUILDS, recorder=RECORDER, absolute_limit=TOL,
                window=36, full_period=False, intervals_per_build=steps,
                cell_stage_checks_per_build=2 * 512 * steps,
                changed_intervals_per_build=sum(f["changed_intervals"] for f in frames.values()),
                maxima={k: max(f["maxima"][k] for f in frames.values()) for k in METRICS})


def check_ordered(root, summary):
    """Expand all four receipts per frame from shared fixed-order interval rows."""
    data = (root / "ordered.json.gz").read_bytes()
    require(sha(data) == "1f1b4393b28435dacebd315a9391a0badf92a22f52d1593207a9698080ae019d", "ordered packet")
    frames = json.loads(gzip.decompress(data))
    require(frames.keys() == summary["frames"].keys(), "ordered cases")
    for offset, name in enumerate(f"{wave}-{b}" for b in range(3)
                                  for wave in ("standing", "travelling")):
        frame = frames[name]
        old = summary["frames"][name]
        rows = frame["intervals"]
        result = reduce_rows(rows, old["intervals"])
        require(all(result[key] == old[key] for key in
                    ("lost", "gained", "changed_intervals", "distinguishes")),
                "different face changes or controls")
        expected = {}
        for j, build in enumerate(("reference", "current")):
            receipt = dict(old["runs"][build])
            del receipt["sha256"], receipt["review_job"]
            packet = dict(fit="fixed-order-normal-equations", intervals=rows, record=receipt)
            digest = sha(json.dumps(packet, sort_keys=True, allow_nan=False).encode())
            for start in (2618, 2630):
                expected[str(start + 2 * offset + j)] = digest
        require(frame["runs"] == expected, "different ordered measurement or run")
    return max(max(r["predictor"], r["corrector"]) for f in frames.values()
               for r in f["intervals"])


def check(root, record=False):
    data = measure(root)
    body = (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    file = root / "verification.json"
    if record:
        with file.open("xb") as stream:
            stream.write(body)
    require(file.read_bytes() == body, "measurement and receipt mismatch")
    return data


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=DEFAULT)
    cli.add_argument("--record", action="store_true")
    args = cli.parse_args()
    result = check(**vars(args))
    print("Fixed-order maximum", check_ordered(args.root, result))
    print(result["cell_stage_checks_per_build"], "cell-stage checks per build", result["maxima"])
