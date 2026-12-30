"""Verify the frozen transport records and compare matched endpoints.

The optional directory contains one subdirectory per REANA workflow name.
Each contains the downloaded states.bin.xz. No solver is invoked here.
"""
import argparse
import csv
import json
import lzma
import math
from pathlib import Path

from measure import BASELINE, checkpoints, read, require, sha

HERE = Path(__file__).resolve().parent
TUBE = HERE.parent
GRIDS = (16, 32, 64)
ENERGY = "energy_over_initial"
AXIAL = "mean_abs_axial_over_initial_rms"
VECTOR = "translated_initial_vector_l1_over_scale"
PANELS = {"B2": ENERGY, "Bz": AXIAL}
PINS = {
    "rectangular/through-32.json": BASELINE,
    "rectangular/full/full.json": "731c4e78672cc29d0aeb8cba3da8e802285194613c3abe63c2acaf051f1db40b",
    "crossing/summary.json": "9aa06fa97d5a53af7e50063f40d02d26d3d14b29ec7208bca8383c58e67079b5",
    "figure-15/readings.csv": "5b57f964b6b3d7b2e8aeb1d3828b919640145ae91304a7b011d20979f41fe328",
}


def source(name):
    data = (TUBE/name).read_bytes()
    require(sha(data) == PINS[name], name)
    return data


def close(actual, expected):
    """Allow differences in norm rounding across libm / Python versions."""
    if isinstance(expected, dict):
        return (isinstance(actual, dict) and actual.keys() == expected.keys()
                and all(close(actual[k], v) for k, v in expected.items()))
    if isinstance(expected, list):
        return (isinstance(actual, list) and len(actual) == len(expected)
                and all(close(a, b) for a, b in zip(actual, expected)))
    if isinstance(expected, float):
        return math.isclose(actual, expected, rel_tol=1e-12, abs_tol=1e-15)
    return actual == expected


def receipt(entry, inputs):
    progress = entry["progress"]
    if isinstance(progress, dict):
        progress = json.dumps(progress, sort_keys=True, allow_nan=False) + "\n"
    digest = sha(progress.encode())
    require(entry["output_sha256"] == digest, "progress digest")
    require(entry["inputs"] == inputs, "unmatched inputs")
    lines = [entry["start"], *entry["resources"]]
    lines.extend(f"{h}  {k}" for k, h in inputs.items())
    lines.extend([entry["end"], "status 0", f"{digest}  progress"])
    require(sha(("\n".join(lines)+"\n").encode()) == entry["receipt_sha256"], "receipt digest")


def verify(records, raw):
    baseline = source("rectangular/through-32.json")
    driver = TUBE.parents[2]/"crates/mhd-vector-pot/examples/inclined-transport.rs"
    require(sha(driver.read_bytes()) == records["driver_sha256"], "changed driver")
    controls, cases = records["controls"], records["cases"]
    rust = {"clock", "periods", "boost", "comoving"}
    require(controls.keys() == rust | {"translation", "schedule", "damage"}, "controls")
    all_runs = [*controls.values(), *cases.values()]
    require(len({x["name"] for x in all_runs}) == len(all_runs), "repeated workflow")
    require(len({x["image_sha256"] for x in all_runs}) == 1, "mixed images")
    test = controls["clock"]["inputs"]["solver"]
    binaries = cases["seed-16"]["inputs"]["solver"]
    reader = sha((HERE/"measure.py").read_bytes())
    for name, run in controls.items():
        if name in rust:
            receipt(run, {"solver": test})
            expect = f"test tests::{name} ... ok"
        else:
            receipt(run, {"measure.py": reader, "test_measure.py": sha((HERE/"test_measure.py").read_bytes())})
            expect = f"test_{name} "
        require(expect in run["progress"] and run["threads"] == run["cpu"] == 1
                and run["memory"] == "2Gi", name)
    seen = set()
    for n in GRIDS:
        variants = ["seed", "fixed", "half", "comoving", "boost"]
        if n < 64:
            variants.append("full")
        for key in variants:
            label = f"{key}-{n}"
            seen.add(label)
            run = cases[label]
            receipt(run, {"solver": binaries, "measure.py": reader, "through-32.json": BASELINE})
            require(run["threads"] == run["cpu"] == 4 and
                    run["memory"] == {16: "3Gi", 32: "8Gi", 64: "32Gi"}[n], "resources")
            r = run["progress"]
            stop = key if key in ("seed", "full") else "short"
            motion = key if key in ("boost", "comoving") else "fixed"
            factor = 2 if key == "half" else 1
            require((r["n"], r["motion"], r["factor"], r["stop"]) == (n, motion, factor, stop), label)
            require(run["args"] == ["timeout", "3600", "python3", "-B", "measure.py",
                                    stop, str(n), motion, str(factor)], "command")
            h = r["history"]
            require([x["step"] for x in h] == checkpoints(n, motion, factor, stop), "steps")
            require(all(x["time"] == x["step"]/(64*n*factor) and x["mean_over_scale"] <= 1e-9
                        for x in h), "time or mean field")
            seed = cases[f"seed-{n}"]["progress"]
            require(h[0] == seed["history"][0] and r["max_seed_a_over_scale"] <= 1e-12
                    and r["initial_energy_over_continuum"] == seed["initial_energy_over_continuum"],
                    "seed mismatch")
            if raw:
                path = raw/run["name"]/"states.bin.xz"
                require(sha(path.read_bytes()) == r["archive_sha256"], label)
                with lzma.open(path, "rb") as stream:
                    got = read(stream, n, motion, factor, stop, baseline)
                expected = {k: v for k, v in r.items() if k not in ("archive_sha256", "solver_peak_kib_linux")}
                require(close(got, expected), f"raw replay {label}")
        fixed = cases[f"fixed-{n}"]["progress"]["history"]
        require(fixed == cases[f"boost-{n}"]["progress"]["history"], "joint boost")
        end = cases[f"comoving-{n}"]["progress"]["history"][-1]
        require(end["relative_rms_b"] == end["relative_rms_a"] == 0., "comoving")
        if n < 64:
            require(fixed == cases[f"full-{n}"]["progress"]["history"][:2], "extension")
    require(seen == cases.keys(), "unexpected cases")
    peak = cases["seed-32"]["progress"]["solver_peak_kib_linux"]
    require(0 < 10*peak <= 32*1024**2, "memory screen")


def compare(records):
    old = json.loads(source("rectangular/through-32.json"))["cases"]
    coarse = json.loads(source("crossing/summary.json"))["cases"]["fixed"]
    fine = json.loads(source("rectangular/full/full.json"))["cases"]["fixed-32"]
    readings = list(csv.DictReader(source("figure-15/readings.csv").decode().splitlines()))
    runs = {k: v["progress"] for k, v in records["cases"].items()}
    report = {}
    for n in GRIDS:
        for stop in (["short", "full"] if n < 64 else ["short"]):
            key = "fixed" if stop == "short" else "full"
            sample = runs[f"{key}-{n}"]["history"][-1]
            row = {"passive": sample, "published_fixed": {}}
            for p in readings:
                if p["mesh"] == "fixed" and int(p["N"]) == n and float(p["t"]) == sample["time"]:
                    metric = PANELS[p["panel"]]
                    row["published_fixed"][metric] = {k: float(p[k]) for k in
                                                      ("estimate", "lower_stroke", "upper_stroke")}
            if n < 64:
                coupled = old[f"fixed-{n}"] if stop == "short" else (coarse if n == 16 else fine)
                h = coupled["history"][-1]
                require(not coupled["failed"] and h["time"] == sample["time"], "coupled endpoint")
                row["coupled"] = {ENERGY: h[ENERGY], AXIAL: h[AXIAL], VECTOR: coupled[VECTOR]}
            if stop == "short":
                half = runs[f"half-{n}"]["history"][-1]
                row["half_minus_primary"] = {k: half[k]-sample[k] for k in
                                             (ENERGY, AXIAL, VECTOR, "relative_rms_a", "relative_rms_b")}
            report[f"{stop}-{n}"] = row
    trends = {}
    for key in ("fixed", "half"):
        for n in (16, 32):
            a, b = [runs[f"{key}-{i}"]["history"][-1] for i in (n, 2*n)]
            trends[f"{key}-{n}-{2*n}"] = dict(
                rms_b_falls=b["relative_rms_b"] < a["relative_rms_b"],
                vector_l1_falls=b[VECTOR] < a[VECTOR],
                absolute_energy_loss_falls=abs(1-b[ENERGY]) < abs(1-a[ENERGY]))
    return dict(endpoints=report, short_refinements=trends)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw", type=Path)
    args = parser.parse_args()
    archive = json.loads((HERE/"runs.json").read_bytes())
    verify(archive, args.raw)
    print(json.dumps(compare(archive), indent=2, sort_keys=True, allow_nan=False))
