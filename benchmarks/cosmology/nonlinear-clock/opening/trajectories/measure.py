"""Compare synchronized particle trajectories at fixed angle and fixed clock."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys
import tempfile

import numpy as np

import driver as d
from driver import require
from receipts import inventory, prerequisites, read
import review as soft

old = soft.old


def summarize(candidate, reference):
    dx, dv = soft.delta(candidate, reference)
    norm = soft.rms(soft.vectors(reference, "v"))
    require(norm > 0 and np.abs(dx).max() < soft.LENGTH/2, "velocity norm or ambiguous displacement")

    def field(values, scale):
        rms = soft.rms(values)
        return dict(rms=rms, scaled=rms/scale, maximum=float(np.linalg.norm(values, axis=1).max()),
                    changed=int(np.any(values != 0, axis=1).sum()))

    return dict(position=field(dx, 0.01), velocity=field(dv, norm))


def load(stage, initial, native, records, packets):
    key = next(iter(records))
    start, end, _, synchronized = d.setup(key)
    require(d.early.digest(initial) == synchronized, "initial synchronized digest")
    source = old.read_particles(initial, old.WINDOW, float(start))
    points = {}
    for key, row in records.items():
        folder = native/key
        if packets:
            soft.late_packets.unpack(packets/key/"endpoint.tar.gz", folder, row)
        require(d.stage(key) == stage and read(folder/"receipt.json") == row and
                all(d.early.digest(folder/name) == value for name, value in row["files"].items()),
                f"{key} native endpoint")
        d.verify(key, (folder/d.FILES[0]).read_text(), (folder/d.FILES[1]).read_text())
        data = old.read_particles(folder/d.FILES[2], old.WINDOW, end)
        require(all(np.array_equal(source[k], data[k]) for k in ("id", "mass")), "IDs or masses")
        points[key] = data
    return source, points


def trends(angle_rows):
    """Compare successive errors as the opening is tightened, including ties."""
    order = list(reversed(list(d.ANGLES)[1:]))
    result = {"order": order}
    for metric in ("position", "velocity"):
        errors = [angle_rows[key][metric]["rms"] for key in order]
        changes = ["decrease" if b < a else "tie" if b == a else "increase"
                   for a, b in zip(errors, errors[1:])]
        result[metric] = dict(changes=changes, strictly_decreasing=all(v == "decrease" for v in changes))
    return result


def late_cases(points, records, checks, cache):
    plan = old.protocol()
    limits = read(old.PLAN)["limits"]
    require(limits == dict(position_rms_over_softening=0.00207873, relative_velocity_rms=0.0005504),
            "clock limits changed")

    def extract(key):
        old.extract(points[key], cache/(key+".npz"), records[key])

    with ThreadPoolExecutor(4) as pool:
        list(pool.map(extract, points))
    spectra = {k: old.structure(cache, k, dict(records[k]), None, plan) for k in points}

    def compare(a, b):
        result = dict(candidate=a, reference=b, files=records[a]["files"], **summarize(points[a], points[b]))
        old.structure(cache, a, result, spectra[b], plan)
        del result["files"]
        edges = plan["haloes"]["count_edges"]
        groups = result["groups"]
        baseline = np.histogram(np.bincount(spectra[b][1]), bins=edges)[0].tolist()
        require(len(result["bands"]) == 4 and len(groups["counts"]) == len(baseline) == len(edges)-1,
                "power or halo inventory")
        groups.update(reference_counts=baseline, signed_counts=[x-y for x, y in zip(groups["counts"], baseline)])
        return result

    timing, opening, differences = {}, {}, {}
    for steps in (62, 123):
        base = f"t000-s{steps}"
        angles = {tag: compare(f"{tag}-s{steps}", base) for tag in d.ANGLES if tag != "t000"}
        opening[str(steps)] = dict(open_minus_direct=compare(base, f"eps010-s{steps}"),
                                   finite_minus_open=angles, trends=trends(angles))
    for tag in d.ANGLES:
        a, b = tag+"-s62", tag+"-s123"
        row = timing[tag] = compare(a, b)
        checks[tag+"_position"] = row["position"]["scaled"] <= limits["position_rms_over_softening"]
        checks[tag+"_velocity"] = row["velocity"]["scaled"] <= limits["relative_velocity_rms"]
        checks[tag+"_power"] = all(band["passed"] for band in row["bands"])
        if tag != "t000":
            differences[tag] = soft.cross_clock(soft.delta(points[a], points["t000-s62"]),
                                                soft.delta(points[b], points["t000-s123"]))
    return dict(opening=opening, clock=timing, response_difference=differences, limits=limits,
                group_edges=plan["haloes"]["count_edges"], power_protocol=old.PROTOCOL)


def measure(stage, initial, native, previous=None, packets=None):
    pins, direct = prerequisites()
    records = inventory(stage)
    source, points = load(stage, initial, native, records, packets)
    if stage == "early":
        reference = points["t000-s1"]
        angles = {k: summarize(points[k+"-s1"], reference) for k in d.ANGLES if k != "t000"}
        data = dict(open_minus_direct=summarize(reference, points["direct-s1"]),
                    finite_minus_open=angles, trends=trends(angles))
    else:
        require(previous is not None, "missing direct trajectories")
        for key in ("eps010-s62", "eps010-s123"):
            records[key] = direct[key]
            points[key] = soft.particles(previous, key, records[key], source)
    drift = {k: soft.momentum_error(p, source) for k, p in points.items()}
    checks = {k+"_momentum": v < 1e-10 for k, v in drift.items()}
    if stage == "late":
        with tempfile.TemporaryDirectory() as work:
            data = late_cases(points, records, checks, Path(work))
    return dict(schema="openmhd-c1-opening-trajectories-v1", stage=stage, binary=d.late.BINARY,
                initial=d.early.digest(initial), prerequisites=pins, angles=d.ANGLES, drift=drift,
                endpoints={k: v["files"][d.FILES[2]] for k, v in records.items()},
                checks=checks, controls_passed=all(checks.values()), **data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("early", "late"))
    parser.add_argument("initial", type=Path, help="eleven-column synchronized initial catalogue")
    parser.add_argument("native", type=Path)
    parser.add_argument("--previous", type=Path, help="late direct softening trajectory root")
    parser.add_argument("--packets", type=Path, help="extract KEY/endpoint.tar.gz before analysis")
    args = parser.parse_args()
    report = measure(**vars(args))
    print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    sys.exit(0 if report["controls_passed"] else 1)
