#!/usr/bin/env python3
"""Replay the nine fixed-length force captures against both archived Ewald splits."""

import argparse
import gzip
import io
import json
import math
from pathlib import Path
import re
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
LATE = HERE.parent
CLOSE = LATE / "close"
SIDES = (128, 256, 512)
SPLITS = (4, 6)
COUNTS = {"stride": 64, "close": 2339, "dense": 128}
UNITS = "(km/s)^2/(Mpc/h)"


def require(ok, label):
    if not ok:
        raise ValueError(label)


def native_table(raw, catalogue, shift, side, box):
    """Keep the original inventory and periodic displacement checks for every row."""
    ids, mass, positions = catalogue
    stream = io.BytesIO(raw)
    require(stream.readline() == b"id,mass,x,y,z,gx,gy,gz\n"
            and raw.endswith(b"\n") and raw.count(b"\n") == len(ids)+1, "native header or count")
    data = np.loadtxt(stream, delimiter=",", dtype=np.float64, comments=None, ndmin=2)
    require(data.shape == (len(ids), 8) and np.isfinite(data).all()
            and np.array_equal(data[:, 0], ids) and np.array_equal(data[:, 1], mass),
            "native ID, mass or force inventory")
    x = data[:, 2:5]
    delta = x - positions - np.asarray(shift, dtype=float)*(box/side)
    delta -= box*np.rint(delta/box)
    require(np.all(x >= 0.) and np.all(x < box) and np.max(np.abs(delta)) < 1e-11,
            "native displacement")
    return data[:, 5:].copy()


def common(key, raw_sha, previous_sha, vectors, archived):
    """At the common split and mesh, check the full table and all signed samples."""
    require(raw_sha == previous_sha and set(vectors) == set(archived)
            and all(np.array_equal(vectors[g], archived[g]) for g in vectors),
            f"{key}: changed common native table or signed vectors")


def decompose(origin, half, ref):
    """Use the same reference amplitude for the phase mean and half-difference."""
    require(origin.shape == half.shape == ref.shape and ref.ndim == 2 and ref.shape[1] == 3
            and len(ref) and all(np.isfinite(v).all() for v in (origin, half, ref)),
            "invalid phase vectors")

    def rms(x):
        return math.sqrt(float(np.sum(x*x))/len(x))

    amplitude = rms(ref)
    error, sensitivity = rms((origin+half)/2-ref), rms((half-origin)/2)
    require(0 < amplitude < math.inf and math.isfinite(error) and math.isfinite(sensitivity),
            "phase norm")
    return dict(reference_rms=amplitude, mean_error_rms=error, half_difference_rms=sensitivity,
                mean_relative_rms=error/amplitude, half_difference_relative_rms=sensitivity/amplitude)


def trends(reference):
    """Report each strict inequality separately. Ties are not improvements."""
    output = {}
    for phase in ("origin", "half"):
        for alpha in SPLITS:
            label = f"{phase}-a{alpha}"
            values = [reference[f"{side}-{label}"]["relative_rms"] for side in SIDES]
            flags = [b < a for a, b in zip(values, values[1:])]
            output[label] = dict(relative_rms=values, successive_decreases=flags,
                                 strictly_decreasing=all(flags))
    return output


def failures(result):
    """List all registered failed comparisons, including a failed reference gate."""
    failed = []
    for group, cohort in result["cohorts"].items():
        if not cohort["ewald"]["passed"]:
            failed.append(f"{group}/ewald")
        failed.extend(f"{group}/{k}" for k, row in cohort["reference"].items() if not row["passed"])
    for category in ("translations", "grids"):
        failed.extend(f"{category}/{k}" for k, row in result[category].items() if not row["passed"])
    return failed


def historical_receipts(old, digests):
    """Verify the archived commands and hashes without needing the old full CSVs."""
    inputs = {"initial.csv": old.SOURCE, "solver": old.BINARY,
              "softening_case.py": old.sha((old.SOFT / "softening_case.py").read_bytes())}
    for side in SIDES:
        for phase in old.SHIFTS:
            key = f"{side}-{phase}"
            if key == "512-origin":
                name, script, logs = "eps010", "softening_case.py", old.SOFT / "logs"
                solver, files = old.arguments(name), inputs
            else:
                name, script, logs = key, "mesh_case.py", LATE / "logs"
                solver, files = old.command(key), {**inputs, script: old.sha((LATE / script).read_bytes())}
            receipt = old.verified(logs, name, ["python3", "-B", script, name], files, 8, "20Gi")
            require(receipt["case"] == name and receipt["initial"] == old.SOURCE
                    and receipt["binary"] == old.BINARY and receipt["revision"] == old.REVISION
                    and receipt["command"] == solver and receipt["raw"] == digests[key],
                    f"{key}: archived native receipt")


def references(old, close, catalogue):
    ids, mass, positions = catalogue
    unit = old.G*math.fsum(mass)/old.BOX**2
    prior = json.loads((LATE / "results.json").read_bytes())
    report = json.loads((CLOSE / "results.json").read_bytes())
    packet = (CLOSE / "samples.json.gz").read_bytes()
    require(old.sha(packet) == report["samples"]["gzip_sha256"], "changed close packet")
    raw = gzip.decompress(packet)
    require(old.sha(raw) == report["samples"]["raw_sha256"], "changed close samples")
    signed = json.loads(raw)
    require(all(row["source"] == old.SOURCE and row["binary"] == old.BINARY
                and row["native_sha256"] == prior["native_sha256"] for row in (prior, report, signed))
            and signed["schema"] == "openmhd-c1-close-samples-v1"
            and report["schema"] == "openmhd-c1-close-accuracy-v1" and report["a"] == 1
            and report["g_unit"] == unit and report["box"] == old.BOX
            and report["softening"] == 0.01 and report["spline_radius"] == 2.8*0.01
            and signed["units"] == report["units"] == UNITS, "archived force conventions")
    historical_receipts(old, prior["native_sha256"])

    manifest_raw = (CLOSE / "targets.json").read_bytes()
    manifest = json.loads(manifest_raw)
    selected = close.geometry(manifest, positions)
    targets = {"stride": old.TARGETS, **selected}
    inputs = {"initial.csv": old.SOURCE, "targets.json": old.sha(manifest_raw),
              "ewald.py": old.sha((LATE / "ewald.py").read_bytes()),
              "close_force.py": old.sha((CLOSE / "close_force.py").read_bytes())}
    require(inputs == report["inputs"] and signed["targets_sha256"] == inputs["targets.json"]
            and {g: len(v) for g, v in targets.items()} == COUNTS
            and np.array_equal(prior["target_ids"], ids[targets["stride"]]), "target census")
    for group in close.GROUPS:
        require(np.array_equal(signed["cohorts"][group]["ids"], ids[targets[group]]),
                f"{group}: archived ID order")
    refs = {}
    for alpha in SPLITS:
        stride, support = old.reference(LATE / "logs", alpha, catalogue)
        require(support == (prior["nearest"], prior["overlaps"]), "stride support census")
        others = close.reference(CLOSE / "logs", inputs, manifest, selected, alpha, unit)
        for group in close.GROUPS:
            require(np.array_equal(others[group], signed["cohorts"][group]["ewald"][str(alpha)]),
                    f"{group}: changed reference vectors for split {alpha}")
        refs[alpha] = {"stride": stride, **others}
        for group, field in refs[alpha].items():
            require(field.shape == (COUNTS[group], 3) and np.isfinite(field).all(),
                    f"{group}: incomplete Ewald vectors")
    previous = {"stride": prior["samples"]}
    previous.update({g: signed["cohorts"][g]["native"] for g in close.GROUPS})
    return targets, refs, previous, prior["native_sha256"], unit, inputs


def capture(old, driver, native, key, catalogue, inputs):
    receipt = old.verified(HERE / "logs", key, ["python3", "-B", "physical_case.py", key],
                           inputs, 8, "20Gi")
    require(receipt["case"] == key and receipt["initial"] == old.SOURCE
            and receipt["binary"] == inputs["solver"] and receipt["command"] == driver.command(key),
            f"{key}: command or inputs")
    packet = (native / (key+".csv.gz")).read_bytes()
    require(old.sha(packet) == receipt["packet"], f"{key}: compressed packet")
    raw = gzip.decompress(packet)
    require(old.sha(raw) == receipt["raw"], f"{key}: native digest")
    side, phase = key.split("-")
    return native_table(raw, catalogue, old.SHIFTS[phase], int(side), old.BOX), receipt["raw"]


def reduce_physical(initial, native, sample_path=None):
    # Keep the synthetic controls independent of the archived project layout.
    sys.path[:0] = [str(LATE), str(CLOSE), str(LATE.parent / "softening")]
    import review as old
    import reduce_close as close
    import physical_case as driver

    catalogue = old.read_catalogue(initial)
    require(driver.SOURCE == old.SOURCE and driver.SIDES == old.SIDES == SIDES
            and {k: tuple(v) for k, v in driver.PHASES.items()} == old.SHIFTS
            and np.all(catalogue[1] == catalogue[1][0]), "late capture matrix")
    targets, refs, previous, prior, unit, reference_inputs = references(old, close, catalogue)
    meta = json.loads((HERE / "logs/provenance.json").read_text())
    binary = meta["binaries"]["cosmology-box"]
    require(re.fullmatch("[0-9a-f]{64}", binary), "invalid solver digest")
    inputs = {"solver": binary, "initial.csv": old.SOURCE,
              "physical_case.py": old.sha((HERE / "physical_case.py").read_bytes())}
    cohorts, samples = {}, {}
    for group, indices in targets.items():
        agreement = close.score(refs[4][group], refs[6][group], 2e-9)
        cohorts[group] = dict(count=len(indices), ewald=agreement, reference={}, phase={}, refinement={})
        samples[group] = dict(ids=catalogue[0][indices].tolist(), native={},
                              ewald={str(a): refs[a][group].tolist() for a in SPLITS})
    ready = all(c["ewald"]["passed"] for c in cohorts.values())
    out = dict(schema="openmhd-c1-physical-split-v1", source=old.SOURCE, binary=binary, inputs=inputs,
               reference_inputs=reference_inputs, a=1., box=old.BOX, softening=0.01, units=UNITS,
               g_unit=unit, split_length=1.171875, cutoff=9.375, sides=SIDES,
               normalized_tail_bound={a: old.tail_bound(a, old.SPLITS[a]) for a in SPLITS},
               references_agree=ready, cohorts=cohorts, native_sha256={}, translations={}, grids={})
    origins = {}
    for side in SIDES:
        for phase in ("origin", "whole", "half"):
            key = f"{side}-{phase}"
            field, digest = capture(old, driver, native, key, catalogue, inputs)
            out["native_sha256"][key] = digest
            if phase == "origin":
                origins[side] = field
            else:
                limit = 1e-8 if phase == "whole" else 0.02
                out["translations"][key] = old.metrics(field, origins[side], limit)
            subset = {g: field[indices] for g, indices in targets.items()}
            if side == 128:
                common(key, digest, prior[key], subset, {g: rows[key] for g, rows in previous.items()})
            for group, vectors in subset.items():
                samples[group]["native"][key] = vectors.tolist()
                if not ready:
                    continue
                for alpha in SPLITS:
                    ref = refs[alpha][group]
                    cohorts[group]["reference"][f"{key}-a{alpha}"] = close.score(vectors, ref, 0.05)
                    if phase == "half":
                        origin = origins[side][targets[group]]
                        cohorts[group]["phase"][f"{side}-a{alpha}"] = decompose(origin, vectors, ref)
    for i, side in enumerate(SIDES):
        for finer in SIDES[i+1:]:
            out["grids"][f"{side}-{finer}"] = old.metrics(origins[side], origins[finer], 0.05)
    if ready:
        for cohort in cohorts.values():
            cohort["refinement"] = trends(cohort["reference"])
    out["common_128_identical"] = True
    out["failures"] = failures(out)
    out["passed"] = not out["failures"]
    if sample_path is not None:
        payload = dict(schema="openmhd-c1-physical-samples-v1", source=old.SOURCE, binary=binary,
                       targets_sha256=reference_inputs["targets.json"], native_sha256=out["native_sha256"],
                       units=UNITS, a=1., split_length=out["split_length"], cohorts=samples)
        out["samples"] = close.save_samples(sample_path, payload)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("--samples", type=Path)
    args = parser.parse_args()
    result = reduce_physical(args.initial, args.native, args.samples)
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(int(not result["passed"]))
