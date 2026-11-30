"""Review an original F02 crossing or reduce its three independently reviewed resolutions."""

import argparse
import hashlib
import json
import math
import struct
from pathlib import Path
from uuid import UUID

import numpy as np
from compact_diagnostics import centroid_fields, ladder_trend, measure
from compact_field import box_energy, profile
from m2b_periodic_geometry import cartesian, irregular
from m2c_compact_mesh import cell_fields
from m2c_one_box import FLOW, MESHES, MOTIONS, check, reuse_epoch_ridges, shear_velocity, transport_profile
from m2c_shared_face_spatial import positions

OUTPUTS = {"result.json", "observations.npz", "trajectory.jsonl", "native.stderr", "native.bin"}


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as f:
        h = hashlib.sha256()
        for b in iter(lambda: f.read(1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def numerical_match(actual, expected):
    if type(actual) is dict:
        return (
            type(expected) is dict
            and set(actual) == set(expected)
            and all(numerical_match(v, expected[k]) for k, v in actual.items())
        )
    if type(actual) is list:
        return (
            type(expected) is list
            and len(actual) == len(expected)
            and all(numerical_match(a, b) for a, b in zip(actual, expected))
        )
    if type(actual) is float:
        return type(expected) in (float, int) and math.isclose(
            actual, expected, rel_tol=2e-13, abs_tol=1e-21
        )
    return type(actual) is type(expected) and actual == expected


def native_endpoint(raw, n, *, transport=None):
    _, name, _ = transport_profile({} if transport is None else {"transport": transport})
    label = name.encode("ascii")
    header = 8 + len(label)
    size = n**3
    check(
        len(raw) == header + 16 + 56 + size * 16 * 8
        and struct.unpack_from("<Q", raw)[0] == len(label)
        and raw[8:header] == label,
        "original native stream size and label",
    )
    count, steps, clock, dt_min, dt_max, mean, *gauge = struct.unpack_from("<QQ7d", raw, header)
    check(
        count == size
        and steps > 0
        and clock == 1.0
        and 0 < dt_min <= dt_max <= 1.0
        and mean >= 0
        and all(map(math.isfinite, [mean, *gauge])),
        "native steps/time/mean/gauge",
    )
    rows = np.frombuffer(raw, dtype="<f8", offset=header + 72).reshape(size, 16)
    check(np.isfinite(rows).all(), "finite original native fields")
    return steps, dt_min, dt_max, mean, gauge, rows


def trajectory(entries, steps, report, motion):
    check(
        entries[0]["time"] == 0
        and entries[0]["input_sha256"] == report["initial_input_sha256"]
        and len(bytes.fromhex(entries[0]["input_sha256"])) == 32
        and entries[0]["response"][0] == "ready"
        and float(entries[0]["response"][1]) > 0
        and entries[-1]["command"] == "finish"
        and entries[-1]["response"][0] == "finished"
        and float(entries[-1]["response"][2]) == 1
        and int(entries[-1]["response"][1]) == steps,
        "original native trajectory endpoints",
    )
    if motion != "deforming":
        check(
            len(entries) == 3
            and entries[1]["command"] == "steady"
            and entries[1]["response"][0] == "at"
            and float(entries[1]["response"][1]) == 1.0,
            "entire steady crossing",
        )
        return 0.0
    clock = 0.0
    accepted = 0
    max_speed_difference = 0.0
    smallest = math.inf
    largest = 0.0
    for line in entries[1:-1]:
        target = line["target"]
        tag, t, bound = line["response"]
        check(
            line["from"] == clock
            and clock < target <= 1
            and len(bytes.fromhex(line["input_sha256"])) == 32
            and line["faces"] > 0
            and float(bound) > 0,
            "original endpoint and clock",
        )
        if tag == "at":
            check(float(t) == target, "changed accepted endpoint")
            smallest = min(smallest, target - clock)
            largest = max(largest, target - clock)
            max_speed_difference = max(
                max_speed_difference, line["max_centroid_site_speed_difference"]
            )
            clock = target
            accepted += 1
        else:
            check(
                tag == "retry" and float(t) == clock and float(bound) < target - clock,
                "retry advanced the clock",
            )
    check(
        clock == 1
        and accepted == steps
        and len(entries) - 2 == report["diagnostics"]["epoch_attempts"]
        and smallest == report["min_dt"]
        and largest == report["max_dt"],
        "all deforming stages",
    )
    return max_speed_difference


def case(directory):
    terminal, svc, inputs, selection, report = [
        read(directory / n)
        for n in ("terminal.json", "service.json", "inputs.json", "selection.json", "result.json")
    ]
    uid = terminal["id"]
    check(
        str(UUID(uid)) == uid
        and terminal["status"] == "finished"
        and terminal["version"] == 1
        and terminal["workflow"] == svc["workflow"]
        and uid == svc["uuid"] == inputs["uuid"]
        and report["selection"] == selection
        and report["schema"] == "openmhd-f02-evolution-v1",
        "original F02 terminal and input identity",
    )
    check(
        svc["spec"] == digest(directory / "reana.yaml") == inputs["files"]["reana.yaml"]["sha256"]
        and svc["inputs"] == digest(directory / "inputs.json")
        and inputs["files"]["selection.json"]["sha256"] == digest(directory / "selection.json")
        and all(inputs["files"][k]["sha256"] == v for k, v in selection["inputs"].items())
        and bool(selection["binary_parts"])
        and all(k in selection["inputs"] for k in selection["binary_parts"])
        and set(svc["outputs"]) == OUTPUTS
        and set(report["artifacts"]) == OUTPUTS - {"result.json"},
        "released spec, input and output inventories",
    )
    for k, receipt in svc["outputs"].items():
        path = directory / k
        check(
            receipt == dict(bytes=path.stat().st_size, sha256=digest(path))
            and (k == "result.json" or report["artifacts"][k] == receipt["sha256"]),
            "original output " + k,
        )
    family, kind, motion, n = (
        selection["mesh"],
        selection["field"],
        selection["motion"],
        selection["n"],
    )
    profile(kind)
    transport_profile(selection)
    reuse_epoch_ridges(selection)
    check(
        type(n) is int
        and n in (8, 16, 32)
        and family in MESHES
        and motion in MOTIONS
        and selection["benchmark"] == "F02"
        and selection["mean"] == "zero"
        and selection["threads"] == 2,
        "registered case",
    )
    lineage = {
        k: selection[k]
        for k in ("source", "protocol", "parent", "binary_sha256", "mesh", "field", "motion")
    }
    lineage.update({k: selection[k] for k in ("transport", "geometry") if k in selection})
    check(
        all(len(bytes.fromhex(lineage[k])) == 20 for k in ("source", "protocol"))
        and len(bytes.fromhex(lineage["binary_sha256"])) == 32
        and str(UUID(lineage["parent"])) == lineage["parent"],
        "source, protocol, executable and build identity",
    )
    proof = dict(
        schema="openmhd-f02-case-review-v1",
        n=n,
        origin=uid,
        service_sha256=digest(directory / "service.json"),
        inputs_sha256=svc["inputs"],
        result_sha256=svc["outputs"]["result.json"]["sha256"],
        lineage=lineage,
        complete=report["complete"],
        passed=False,
    )
    check(type(report["complete"]) is bool and type(report["passed"]) is bool, "typed case outcome")
    if not report["complete"]:
        check(not report["passed"], "incomplete case claims a pass")
        return dict(proof, error=report["error"], detail=report["detail"])
    steps, dt_min, dt_max, mean, gauge, rows = native_endpoint(
        (directory / "native.bin").read_bytes(), n, transport=selection.get("transport")
    )
    check(
        report["native_output_sha256"] == svc["outputs"]["native.bin"]["sha256"]
        and report["time"] == 1
        and steps == report["steps"] == report["diagnostics"]["native_steps"]
        and (dt_min, dt_max, mean, gauge)
        == (
            report["min_dt"],
            report["max_dt"],
            report["max_stage_mean_error"],
            report["uniform_gauge"],
        ),
        "original native endpoint and report",
    )
    accepted_speed_difference = trajectory(
        [json.loads(line) for line in (directory / "trajectory.jsonl").read_bytes().splitlines()],
        steps,
        report,
        motion,
    )
    with np.load(directory / "observations.npz", allow_pickle=False) as snap:
        check(len(snap.files) == len(set(snap.files)), "duplicate array name")
        raw = {k: snap[k] for k in snap.files}
    fixed = {
        "initial_sites",
        "initial_centroids",
        "initial_volumes",
        "initial_a",
        "initial_discrete_b",
        "centroid",
        "volumes",
        "potential",
        "magnetic",
        "dimensional_divergence",
        "point_reference_a",
        "point_reference_b",
        "point_region",
        "initial_point_reference_b",
        "initial_point_region",
        "volume_reference_lower",
        "volume_reference_upper",
    }
    check(
        set(raw)
        == fixed
        | {p + "_face_" + k for p in ("initial", "final") for k in ("left", "right", "image")},
        "original F02 array inventory",
    )
    for k in fixed:
        v = raw[k]
        if "region" in k:
            check(v.shape == (n**3,) and v.dtype == np.uint8, "point region shape and type")
        else:
            shape = (n**3,) if "volumes" in k else (n**3, 3)
            check(
                v.shape == shape
                and v.dtype == np.float64
                and ("point_reference_b" in k or np.isfinite(v).all()),
                "cell shape and precision " + k,
            )
    for k, original in (
        ("centroid", rows[:, :3]),
        ("volumes", rows[:, 3]),
        ("potential", rows[:, 4:7]),
        ("initial_discrete_b", rows[:, 7:10]),
        ("magnetic", rows[:, 10:13]),
        ("dimensional_divergence", rows[:, 13:16]),
    ):
        check(np.array_equal(original, raw[k]), "original native cell words " + k)
    pts = positions(n, family)
    check(np.array_equal(pts, raw["initial_sites"]), "registered original generator words")
    initial = cartesian(n, pts) if family == "regular" else irregular(n, pts)
    cubic = family == "regular" and motion != "deforming"
    if motion == "deforming":
        mesh = irregular(n, pts + shear_velocity(pts), padding=4)
        mesh["periodic_padding"] = 4
    else:
        mesh = initial
    shift = FLOW if motion == "comoving" else np.zeros(3)
    for name, m in (("initial", initial), ("final", mesh)):
        for face in ("left", "right", "image"):
            check(
                np.array_equal(raw[name + "_face_" + face], m[face]),
                "reconstructed owner/image inventory",
            )
    check(
        np.array_equal(initial["cell"], raw["initial_centroids"])
        and np.array_equal(mesh["cell"] + shift, rows[:, :3])
        and np.array_equal(initial["vol"], raw["initial_volumes"])
        and np.array_equal(mesh["vol"], raw["volumes"])
        and all(
            abs(math.fsum(m["vol"]) - 1) <= 1e-10 and np.all(m["vol"] > 0) for m in (initial, mesh)
        ),
        "initial and final metric words and unit volume",
    )
    lo, hi, ref = cell_fields(n, mesh, cubic, kind, 1, shift)
    check(
        np.array_equal(lo, raw["volume_reference_lower"])
        and np.array_equal(hi, raw["volume_reference_upper"])
        and ref == report["reference"],
        "reproduced face quadrature on the original cell coordinates",
    )
    for t, pos, a, b, tags in (
        (0, initial["cell"], "initial_a", "initial_point_reference_b", "initial_point_region"),
        (1, rows[:, :3], "point_reference_a", "point_reference_b", "point_region"),
    ):
        refa, refb, region = centroid_fields(pos, t, kind)
        check(
            np.array_equal(refa, raw[a])
            and np.array_equal(refb, raw[b], equal_nan=True)
            and np.array_equal(region, raw[tags]),
            "point target and original cusp/edge masks",
        )
    stats = measure(raw, kind)
    check(
        numerical_match(stats, report["measurements"])
        and list(map(str, box_energy(kind))) == report["continuum_box_magnetic_energy"],
        "recomputed errors, field energies, extrema and winding",
    )
    checks = {"cell_reference_width": float(np.max(hi - lo)) <= 1e-7}
    if motion == "comoving":
        checks.update(
            discrete_a_drift=stats["max_discrete_a_change"] <= 1e-10,
            discrete_b_drift=stats["max_discrete_b_change"] <= 1e-10,
        )
    if motion == "deforming":
        check(
            report["max_centroid_site_speed_difference"] >= accepted_speed_difference > 0,
            "actual differential motion",
        )
        checks["deformed_geometry"] = not np.array_equal(initial["cell"], rows[:, :3])
    check(
        checks == report["checks"] and all(checks.values()) == report["passed"],
        "original case verdict",
    )
    return dict(
        proof,
        passed=all(checks.values()),
        checks=checks,
        steps=steps,
        measurements=stats,
        continuum_box_magnetic_energy=report["continuum_box_magnetic_energy"],
        reference=ref,
    )


def reduce_reviews(items):
    check(
        len(items) == 3
        and all(r["schema"] == "openmhd-f02-case-review-v1" for r in items)
        and [r["n"] for r in items] == [8, 16, 32]
        and len({r["origin"] for r in items}) == 3
        and all(r["lineage"] == items[0]["lineage"] for r in items),
        "three original like-for-like resolutions",
    )
    lineage = items[0]["lineage"]
    result = dict(schema="openmhd-f02-ladder-v1", lineage=lineage, levels=items, passed=False)
    if not all(r["complete"] for r in items):
        return result
    trend = ladder_trend([r["measurements"]["magnetic_l1"] for r in items], lineage["field"])
    drift = None
    if lineage["motion"] == "comoving":
        drift = all(
            0 <= r["measurements"][k] <= 1e-10
            for r in items
            for k in ("max_discrete_a_change", "max_discrete_b_change")
        )
    return dict(
        result,
        trend=trend,
        comoving_drift_passed=drift,
        passed=all(r["passed"] for r in items) and trend["passed"] and drift is not False,
    )


def ladder(directory):
    reviews = []
    jobs = []
    for n in (8, 16, 32):
        d = directory / ("n" + str(n))
        t, s, r = [read(d / k) for k in ("terminal.json", "service.json", "review.json")]
        h = digest(d / "review.json")
        check(
            t["status"] == "finished"
            and t["version"] == 1
            and t["id"] == s["uuid"]
            and t["workflow"] == s["workflow"]
            and s["outputs"]["review.json"]
            == dict(bytes=(d / "review.json").stat().st_size, sha256=h)
            and r["origin"] != t["id"],
            "original independent case-review workflow",
        )
        jobs.append(dict(uuid=t["id"], sha256=h))
        reviews.append(r)
    check(
        len({j["uuid"] for j in jobs} | {r["origin"] for r in reviews}) == 6,
        "separate native and review executions",
    )
    return dict(reduce_reviews(reviews), review_workflows=jobs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("case", "ladder"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = (case if args.mode == "case" else ladder)(args.directory)
    args.output.write_text(json.dumps(result, sort_keys=True, allow_nan=False) + "\n")
