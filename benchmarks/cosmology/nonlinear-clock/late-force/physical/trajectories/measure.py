"""Measure the six matched trajectory endpoints using the existing C1 definitions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from case import CASES, CLOCKS, CONTROLS, END, SIDES, SOURCE, check_clock, command, digest, require

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[2]
sys.path.insert(0, str(BASE))
import late_review as old

LIMITS = dict(position_rms_over_softening=0.00207873, relative_velocity_rms=0.0005504)


def prerequisites():
    paths = ["late-force/physical/results.json", "softening/trajectories/results.json",
             "opening/trajectories/late.json"]
    force, softening, opening = (json.loads((BASE / f).read_bytes()) for f in paths)
    require(force["passed"] and not force["failures"] and force["source"] == SOURCE
            and force["common_128_identical"] and force["sides"] == list(SIDES)
            and force["split_length"] == 1.171875, "fixed split precondition")
    for run, verdict, n in [(softening, "passed", 16), (opening, "controls_passed", 27)]:
        require(run[verdict] and run.get("source", run.get("initial")) == SOURCE
                and run["limits"] == LIMITS and len(run["checks"]) == n
                and all(run["checks"].values()), "previous time precondition")
    require(json.loads(old.PLAN.read_bytes())["limits"] == LIMITS, "clock limits")
    return {f: digest(BASE / f) for f in paths}


def receipts():
    meta = json.loads((HERE / "receipts.json").read_bytes())
    require(set(meta["controls"]) == {k for names in CONTROLS.values() for k in names}
            and set(meta["trajectories"]) == set(CASES), "case inventory")
    names = set()
    for key, job in (meta["controls"] | meta["trajectories"]).items():
        lines = job["receipt"].splitlines()
        out = job["progress"]
        require(job["name"] not in names and meta["source"][:8] in job["name"], "workflow identity")
        names.add(job["name"])
        require(sha256(out.encode()).hexdigest() == job["output_sha256"]
                and lines[-2:] == ["status 0", job["output_sha256"] + "  progress"]
                and all(h + "  " + f in lines for f, h in job["inputs"].items()),
                key + " receipt")
        if key in CASES:
            expected = ["timeout", "960", "python3", "-B", "case.py", key]
            cpus, memory = 8, "20Gi"
        else:
            expected = ["timeout", "240", "./solver", "--exact", "tests::" + key, "--nocapture"]
            cpus, memory = 4, "6Gi"
            require(f"test tests::{key} ... ok" in out and "test result: ok. 1 passed; 0 failed" in out,
                    key + " individual control")
        require(job["args"] == expected and job["threads"] == job["cpu"] == cpus
                and job["memory"] == memory, key + " command or resources")
    jobs = meta["trajectories"]
    require(len({r["inputs"]["solver"] for r in jobs.values()}) == 1, "mixed solver builds")
    result = {}
    for key, job in jobs.items():
        row = json.loads(job["progress"])
        require(job["inputs"]["initial.csv"] == row["initial"] == SOURCE
                and job["inputs"]["case.py"] == digest(HERE / "case.py")
                and row["case"] == key and row["command"] == command(key)
                and row["binary"] == job["inputs"]["solver"], key + " metadata")
        check_clock(key, row["epochs"])
        result[key] = row
    return meta["source"], result


def read_points(path, row):
    require(digest(path) == row["raw"], "endpoint SHA-256")
    return old.read_particles(path, old.WINDOW, END)


def extract(path, cache, row):
    points = read_points(path, row)
    old.extract(points, cache, {"files": {"particles-0001.csv": row["raw"]}})


def vectors(points, prefix):
    return np.column_stack([points[prefix + k] for k in "xyz"])


def rms(v):
    return float(np.sqrt(np.sum(v*v) / len(v)))


def delta(candidate, ref):
    x = vectors(candidate, "") - vectors(ref, "")
    x -= 100. * np.rint(x / 100.)
    return x, vectors(candidate, "v") - vectors(ref, "v")


def measure(start, native, cache):
    require(digest(start) == SOURCE, "wrong matched catalogue")
    initial = old.read_particles(start, old.WINDOW, 1.)
    pins = prerequisites()
    revision, rows = receipts()
    pairs = old.protocol()
    masses = initial["mass"]
    q0 = vectors(initial, "q")
    scale = np.sum(masses * np.linalg.norm(q0, axis=1))
    require(scale > 0., "initial momentum scale")
    spectra, points, drift, checks = {}, {}, {}, {}
    for key, row in rows.items():
        p = points[key] = read_points(native / (key + ".csv"), row)
        require(all(np.array_equal(initial[k], p[k]) for k in ("id", "mass")), key + " catalogue")
        drift[key] = float(np.linalg.norm(masses @ (vectors(p, "q") - q0)) / scale)
        checks[key + "_momentum"] = drift[key] < 1e-10
        files = {"particles-0001.csv": row["raw"]}
        spectra[key] = old.structure(cache, key, dict(files=files), None, pairs)

    def comparison(a, b):
        dx, dv = delta(points[a], points[b])
        require(np.max(np.abs(dx)) < 50., "ambiguous displacement")
        report = {"files": {"particles-0001.csv": rows[a]["raw"]}, "candidate": a, "reference": b}
        old.structure(cache, a, report, spectra[b], pairs)
        del report["files"]
        edges = pairs["haloes"]["count_edges"]
        baseline = np.histogram(np.bincount(spectra[b][1]), bins=edges)[0].tolist()
        groups = report["groups"]
        groups["reference_counts"] = baseline
        groups["signed_counts"] = [c-r for c, r in zip(groups["counts"], baseline, strict=True)]
        for label, change, norm in [("position", dx, 0.01), ("velocity", dv, rms(vectors(points[b], "v")))]:
            report[label] = dict(rms=rms(change), scaled=rms(change)/norm,
                                 maximum=float(np.linalg.norm(change, axis=1).max()),
                                 changed=int(np.any(change != 0., axis=1).sum()))
        return report

    timing, mesh, interaction = {}, {}, {}
    for side in SIDES:
        key = f"m{side}"
        c = timing[key] = comparison(key+"-s4", key+"-s8")
        checks[key+"_position"] = c["position"]["scaled"] <= LIMITS["position_rms_over_softening"]
        checks[key+"_velocity"] = c["velocity"]["scaled"] <= LIMITS["relative_velocity_rms"]
        checks[key+"_power"] = len(c["bands"]) == 4 and all(b["passed"] for b in c["bands"])

    def ratio(a, b):
        return a / b if b else None

    for n in CLOCKS:
        left = comparison(f"m128-s{n}", f"m256-s{n}")
        right = comparison(f"m256-s{n}", f"m512-s{n}")
        row = mesh[f"s{n}"] = {"128_minus_256": left, "256_minus_512": right}
        for variable in ("position", "velocity"):
            a, b = left[variable]["rms"], right[variable]["rms"]
            row[variable] = dict(ratio=ratio(a, b), decreasing=b < a)
    for a, b in zip(SIDES, SIDES[1:]):
        response = [delta(points[f"m{a}-s{n}"], points[f"m{b}-s{n}"]) for n in (4, 8)]
        r = interaction[f"{a}_minus_{b}"] = {}
        for label, x, y in zip(("position", "velocity"), *response):
            require(label != "position" or np.max(np.abs(x-y)) < 50., "ambiguous cross-clock change")
            r[label] = dict(rms=rms(x-y), relative=ratio(rms(x-y), rms(y)))
    return dict(schema="openmhd-c1-fixed-split-trajectory-v1", source=revision,
                binary=rows["m128-s4"]["binary"], initial=SOURCE, prerequisites=pins,
                endpoints={k: v["raw"] for k, v in rows.items()}, a=END,
                power_protocol=old.PROTOCOL, limits=LIMITS, drift=drift, clock=timing,
                mesh=mesh, response_difference=interaction, checks=checks,
                controls_passed=all(checks.values()))


def replay(start, packets, folder):
    _, rows = receipts()
    folder.mkdir(exist_ok=True, parents=True)

    def process(key):
        raw = (packets / key / "endpoint.csv.gz").read_bytes()
        require(sha256(raw).hexdigest() == rows[key]["packet"], key + " packet")
        path = folder / (key + ".csv")
        path.write_bytes(gzip.decompress(raw))
        extract(path, folder / (key + ".npz"), rows[key])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(process, CASES))
    return measure(start, folder, folder)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("packets", type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        report = replay(args.initial, args.packets, Path(tmp))
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if report["controls_passed"] else 1)
