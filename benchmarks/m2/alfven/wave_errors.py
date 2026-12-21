"""Join the original B01 physical endpoint reviews to the signed stage history."""
import argparse
import gzip
import json
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]/"scripts"))
from check_b01_extension import SERIES, verified_prefix, verified_prefixes
from check_b01_gauge import GUIDE, LABELS, ROOT, digest, require


DEFAULT = ROOT/"b01-errors-w52-20261215"
HISTORIES = {52: DEFAULT, 84: ROOT/"b01-errors-w84-20261216", 88: ROOT/"b01-errors-w88-20261216",
             92: ROOT/"b01-errors-w92-20261216", 96: ROOT/"b01-errors-w96-20261220",
             104: ROOT/"b01-errors-w104-20261220", 108: ROOT/"b01-errors-w108-20261220"}
OPERATORS = ("cell_ls", "face_mean", "face_limited")
BUDGET, MEAN, LOCAL = 1.e-10, 1.e-9, 2.e-11
EXTREMA = ("minimum_pressure", "minimum_density")
ERROR = "B_L1_over_amplitude"


def finite(values):
    require(all(type(x) in (float, int) and math.isfinite(x) for x in values), "nonfinite quantity")


def budget(gas, baseline):
    require(len(baseline) == len(gas) == 5, "five gas totals")
    finite([*gas, *baseline])
    mass, energy = baseline[0], baseline[4]
    require(min(mass, energy) > 0., "physical budget scale")
    momentum = mass*math.sqrt(2*energy/mass)
    return max(abs(a-b)/s for a, b, s in zip(gas, baseline, [mass, momentum, momentum, momentum, energy]))


def endpoint(snapshot, baseline, time, step):
    r = snapshot
    require(set(r) == {"time", "step", "cells", "faces", "volume", "volume_mean_B", "gas", "gas_budget",
                       "scaled_mean_drift", *EXTREMA, "A_L1", ERROR, "divergence_rms"}
            and (r["time"], r["step"], r["cells"]) == (time, step, 512)
            and type(r["faces"]) is int and r["faces"] > 512, "endpoint identity")
    div = r["divergence_rms"]
    require(set(div) == set(OPERATORS) and len(r["volume_mean_B"]) == 3, "diagnostics")
    finite([r["volume"], r["gas_budget"], r["scaled_mean_drift"], r["A_L1"], r[ERROR], *div.values(),
            *r["volume_mean_B"], r["minimum_density"], r["minimum_pressure"]])
    require(abs(r["volume"]-1.) <= LOCAL and min(r["minimum_density"], r["minimum_pressure"]) > 0.
            and min(r["A_L1"], r[ERROR], *div.values()) >= 0., "nonphysical endpoint")
    actual = budget(r["gas"], baseline)
    mean = math.dist(r["volume_mean_B"], GUIDE)/math.sqrt(1.01)
    require(actual == r["gas_budget"] <= BUDGET and mean <= MEAN and 0 <= r["scaled_mean_drift"] <= MEAN
            and math.isclose(mean, r["scaled_mean_drift"], rel_tol=2.e-15, abs_tol=0.), "endpoint budgets")


def extract(raw, label, signed):
    require(digest(raw) == signed["review"], "wrong original review")
    r = json.loads(raw)
    c = r["case"]
    wave, boost = label.split("-")
    n = signed["window"]
    require(r["schema"] == "m2c-oblique-metric-checkpoint-review-v1" and r["passed"] is True
            and r["whole_C02"] is False and r["raw_sha256"] == signed["native_sha256"]
            and r["workflow"] == "slurm/"+signed["job"]
            and (c["wave"], c["boost"], c["window"], c["motion"], c["mesh"], c["n"],
                 c["cap_count"], c["event_level"]) == (wave, int(boost), n, "deforming", "regular", 8, 128, 8),
            "physical review identity")
    require(r["intervals"] == signed["accepted_steps"] == len(r["ledgers"])
            and r["clock"]["end"] == signed["end"] == r["checkpoint"]["time"]
            and all(r["clock"][k] == v for k, v in signed["clock"].items())
            and all(r["checkpoint"][k] == v for k, v in signed["checkpoint"].items())
            and r["checkpoint"]["window"] == n, "physical clock")
    return dict(review=signed["review"], window=n, baseline=r["initial_gas"], before=r["initial"],
                after=r["final"], parent=r.get("parent_review_sha256"),
                incoming=r.get("initial_snapshot_sha256"), snapshot=r["snapshot_sha256"])


def check(records, trajectory):
    require(len(records) == len(trajectory) > 0, "incomplete trajectory")
    previous = None
    baseline = records[0]["baseline"]
    for i, (row, signed) in enumerate(zip(records, trajectory), 1):
        require(set(row) == {"review", "window", "baseline", "before", "after", "parent", "incoming", "snapshot"}
                and row["review"] == signed["review"] and row["window"] == signed["window"] == i
                and row["baseline"] == baseline and re.fullmatch("[0-9a-f]{64}", row["snapshot"]),
                "trajectory identity")
        a, b = row["before"], row["after"]
        endpoint(a, baseline, signed["clock"]["start"], 0)
        endpoint(b, baseline, signed["end"], signed["accepted_steps"])
        if previous is None:
            require(row["parent"] is row["incoming"] is None and a["time"] == 0., "initial endpoint")
        else:
            prev = previous["after"]
            require(row["parent"] == previous["review"]["sha256"] and row["incoming"] == previous["snapshot"]
                    and all(a[k] == prev[k] for k in ("time", "gas", "volume_mean_B", "volume", "faces",
                                                       "divergence_rms", *EXTREMA))
                    and abs(a[ERROR]-prev[ERROR]) <= LOCAL, "disconnected endpoints")
        previous = row
    series = [records[0]["before"], *(r["after"] for r in records)]
    maxima = {k: max(x[k] for x in series) for k in ("gas_budget", "scaled_mean_drift", ERROR)}
    minima = {k: min(x[k] for x in series) for k in EXTREMA}
    peak = {k: max(x["divergence_rms"][k] for x in series) for k in OPERATORS}
    return dict(maxima=maxima, minima=minima, divergence_max=peak, initial=series[0][ERROR],
                last=series[-1][ERROR], intervals=sum(x["step"] for x in series))


def campaign(window):
    """The interrupted first attempt at W95 has no accepted successor."""
    for last, group in ((37, "wave-37-047ffd1ad4"),
                        (40, "wave-38-cover-cb0e8bf2d2"),
                        (44, "wave-41-48-f1f9473e62"),
                        (94, "wave-45-128-b2ac54f764"),
                        (128, "wave-95-128-from94-20261220a")):
        if 37 <= window <= last:
            return group
    raise ValueError("outside the extended wave campaign")


def collect(roots, label, trajectory):
    directory, inventory = roots
    locations = [(entry["window"], Path(entry["root"])) for entry in json.loads(inventory.read_bytes())["records"]
                 if entry["label"] == label]
    require(len(locations) == 36 and set(dict(locations)) == set(range(1, 37)), "original locations")
    early = dict(locations)
    wave = label.split("-")[0]
    records = []
    for r in trajectory:
        n = r["window"]
        # The standing W32 high-boost review was recovered in a separate
        # directory, using the original 1483 stream. Its digest is mandatory.
        if (label, n) == ("standing-2", 32):
            require(r["job"] == "1483", "wrong recovered native job")
            case = Path("gauge-recovery-ffc42e0e6b/case")
        elif n in early:
            case = early[n]
        else:
            case = Path(campaign(n))/wave/f"window{n}"/"cases"/label
        require(not case.is_absolute() and ".." not in case.parts, "relative case")
        source = directory/case/"runs"/r["job"]/"review.json"
        records.append(extract(source.read_bytes(), label, r))
    check(records, trajectory)
    return records


def exact_prefix(body, rows, end):
    """Compare the original JSON bytes, including signed zeros and numeric types."""
    require(len(rows) >= end and body == json.dumps(rows[:end], sort_keys=True, allow_nan=False).encode(),
            f"changed physical prefix through window {end}")


def _review(directory, through, frames, latest=None):
    pins, results = {}, {}
    for label in LABELS:
        raw = (directory/(label+".json.gz")).read_bytes()
        pins[label] = digest(raw)
        body = gzip.decompress(raw)
        if latest is not None:
            exact_prefix(body, latest[label], through)
        results[label] = check(json.loads(body), frames[label]["windows"])
    return dict(schema="m2c-b01-wave-error-history-v1", through=through, full_period=through == 128,
                reviews=through*len(LABELS), prefix=digest((SERIES[through]/"verification.json").read_bytes()),
                intervals=sum(r["intervals"] for r in results.values()), files=pins, frames=results)


def review(directory, through):
    frames, _ = verified_prefix(through)
    return _review(directory, through, frames)


def check_prefixes(directory, through):
    """Recheck each historical summary and all six JSON histories in one gauge traversal."""
    latest = {k: json.loads(gzip.decompress((directory/f"{k}.json.gz").read_bytes())) for k in LABELS}
    expected = {end: folder for end, folder in HISTORIES.items() if end < through}
    expected[through] = directory
    for end, frames, _ in verified_prefixes(through):
        if end in expected:
            folder = expected.pop(end)
            summary = _review(folder, end, frames, latest)
            require(summary == json.loads((folder/"verification.json").read_bytes()),
                    f"changed physical summary through window {end}")
            print("Checked all six histories through window", end)
    require(not expected, "missing gauge prefix for a physical archive")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", nargs="?", type=Path, default=DEFAULT)
    cli.add_argument("--through", type=int, default=52, choices=sorted(SERIES))
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--collect", choices=LABELS)
    modes.add_argument("--record", action="store_true")
    modes.add_argument("--check-prefixes", action="store_true",
                       help="also replay and compare every earlier physical archive byte for byte")
    cli.add_argument("--root", type=Path)
    cli.add_argument("--inventory", type=Path)
    args = cli.parse_args()
    if args.check_prefixes:
        check_prefixes(args.directory, args.through)
    elif args.collect:
        require(args.root and args.inventory, "archive and location index")
        histories, _ = verified_prefix(args.through)
        rows = collect((args.root, args.inventory), args.collect, histories[args.collect]["windows"])
        body = json.dumps(rows, sort_keys=True, allow_nan=False).encode()
        with (args.directory/(args.collect+".json.gz")).open("xb") as f:
            f.write(gzip.compress(body, mtime=0))
        print(args.collect, len(rows), "physical reviews")
    else:
        summary = review(args.directory, args.through)
        output = args.directory/"verification.json"
        if args.record:
            with output.open("x") as f:
                json.dump(summary, f, sort_keys=True, indent=2, allow_nan=False)
                f.write("\n")
        require(summary == json.loads(output.read_bytes()), "changed error history")
        print(summary["reviews"], "physical reviews of", summary["intervals"], "intervals")
