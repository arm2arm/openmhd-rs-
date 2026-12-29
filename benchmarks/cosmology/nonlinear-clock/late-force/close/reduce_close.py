#!/usr/bin/env python3
"""Verify the geometry-selected late-state references before reading any PM forces."""

import argparse
import gzip
import io
import json
import math
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
LATE = HERE.parent
SOFT = LATE.parent / "softening"
sys.path[:0] = [str(HERE), str(LATE), str(SOFT)]

from check import enclosed, neighbours
from close_force import PARTS, indices, select
from ewald import BOX, EPSILON, G, RADIUS, SOURCE, SPLITS, enclosed_spline, read_catalogue, tail_bound
from review import BINARY, SHIFTS, SIDES, capture, metrics, require, sha, verified


GROUPS = ("close", "dense")
QUANTILES = [0.5, 0.95, 0.99, 1.]


def geometry(manifest, positions):
    """Rebuild the selection without any PM or Ewald acceleration data."""
    expected = select(positions)
    require(set(manifest) == {"source", *GROUPS} and manifest["source"] == SOURCE,
            "wrong target manifest or snapshot")
    groups = {}
    for group in GROUPS:
        rows = manifest[group]
        require(rows and len(rows) == len(expected[group])
                and all(len(r) == 4 and type(r[0]) is int and type(r[3]) is int for r in rows),
                f"{group}: invalid target inventory")
        data = np.asarray(rows, dtype=float)
        actual = np.asarray(expected[group], dtype=float)
        require(np.isfinite(data).all() and np.array_equal(data[:, [0, 3]], actual[:, [0, 3]])
                and np.allclose(data[:, 1:3], actual[:, 1:3], atol=1e-11, rtol=0.)
                and np.all(np.diff(data[:, 0]) > 0) and np.all(data[:, 1] > 0)
                and np.all(data[:, 2] >= data[:, 1])
                and np.all(data[:, 3] > 0 if group == "close" else data[:, 3] == 0),
                f"{group}: IDs, nearest neighbours or support changed")
        groups[group] = data[:, 0].astype(np.int64) - 1
    require(not np.intersect1d(*groups.values()).size, "overlapping cohorts")
    require(set(PARTS) == {f"close-{j}" for j in range(5)} | {"dense-0"},
            "unexpected reference parts")
    for group, targets in groups.items():
        parts = [indices(manifest, key) for key in PARTS if key.startswith(group + "-")]
        require(all(p.ndim == 1 and p.dtype.kind in "iu" and len(p) and np.all(p[1:] > p[:-1])
                    for p in parts) and np.array_equal(np.sort(np.concatenate(parts)), targets),
                f"{group}: incomplete or duplicate reference coverage")
    return groups


def vector_errors(field, ref):
    """Physical vector norms. Do not divide by an individual particle's force."""
    delta = field - ref
    error = np.linalg.norm(delta, axis=1)
    rms = math.sqrt(float(np.mean(error**2)))
    ref_rms = math.sqrt(float(np.sum(ref * ref)) / len(ref))
    require(np.isfinite(error).all() and math.isfinite(rms) and 0. < ref_rms < math.inf,
            "nonfinite errors or empty reference norm")
    return dict(absolute_rms=rms, reference_rms=ref_rms,
                absolute_error_p50_p95_p99_max=np.quantile(error, QUANTILES).tolist(),
                mean_signed_error_xyz=np.mean(delta, axis=0).tolist())


def score(field, ref, limit):
    result = metrics(field, ref, limit)
    result.update(vector_errors(field, ref))
    return result


def compact_diagnostics(catalogue, manifest, targets):
    """Independent sparse census and compact force only, with no new error cuts."""
    ids, mass, x = catalogue
    # Work in the input's physical length unit, before normalization by L.
    particles = list(zip(ids.tolist(), mass.tolist(), x.tolist()))
    pairs = list(neighbours(particles, RADIUS, BOX))
    require(len(pairs) == 1197 and len(targets) == 2339, "changed late support census")
    i, j, d, r = (np.asarray(column) for column in zip(*pairs))
    endpoints = np.concatenate((i, j))
    counts = np.bincount(endpoints, minlength=len(ids))
    nearest = np.full(len(ids), np.inf)
    np.minimum.at(nearest, endpoints, np.tile(r, 2))
    require(np.array_equal(np.flatnonzero(counts), targets)
            and np.array_equal(counts[targets], [v[3] for v in manifest["close"]])
            and np.allclose(nearest[targets], [v[1] for v in manifest["close"]],
                            rtol=0., atol=1e-11), "sparse support disagrees with selection")

    # Change just the order of subtraction and normalization. Keep the same
    # nearest-image convention, units and three-dimensional norm in both sums.
    dn = x[i] / BOX - x[j] / BOX
    dn = BOX * (dn - np.rint(dn))
    rn = np.array([math.hypot(*v) for v in dn])
    require(np.all(rn > 0.), "distinct close sources collapsed under normalization")
    polynomial = enclosed_spline(r / RADIUS)
    quadrature = np.array([enclosed(v / RADIUS) for v in r])
    normalized = enclosed_spline(rn / RADIUS)

    def compact(displacement, distance, fraction):
        # -G m_j d F(r/h)/r³ at i and the reciprocal acceleration at j.
        pair = displacement * (-G * fraction / distance**3)[:, None]
        directed = np.concatenate((pair * mass[j, None], -pair * mass[i, None]))
        summed = np.zeros((len(targets), 3))
        np.add.at(summed, np.searchsorted(targets, endpoints), directed)
        return directed, summed

    direct, summed = compact(d, r, polynomial)

    def compare(other):
        out = {}
        for name, field, ref in [("directed_pairs", other[0], direct),
                                 ("targets", other[1], summed)]:
            values = vector_errors(field, ref)
            values["relative_rms"] = values["absolute_rms"] / values["reference_rms"]
            out[name] = values
        return out

    return dict(pairs=len(pairs), particles=len(targets), directed_pairs=int(counts.sum()),
                minimum_distance=float(r.min()), max_distance_change=float(np.max(abs(rn - r))),
                max_relative_distance_change=float(np.max(abs(rn - r) / r)),
                max_enclosed_mass_fraction_error=float(np.max(abs(quadrature - polynomial))),
                quadrature_vs_polynomial=compare(compact(d, r, quadrature)),
                normalize_first_vs_subtract_first=compare(compact(dn, rn, normalized)))


def reference(logs, inputs, manifest, groups, alpha, unit):
    """Require one authenticated, finite vector per registered target in each split."""
    modes = SPLITS[alpha]
    bound = tail_bound(alpha, modes)
    require(0. <= bound < 1e-10, f"split {alpha}: excessive normalized Ewald tail")
    ref = {group: np.full((len(group_ids), 3), np.nan) for group, group_ids in groups.items()}
    for part in sorted(PARTS):
        key = f"a{alpha}-{part}"
        args = ["timeout", "900", "python3", "-B", "close_force.py", str(alpha), part]
        data = verified(logs, key, args, inputs, 1, "4Gi")
        require(data["source"] == SOURCE and data["part"] == part and data["alpha"] == alpha
                and data["modes"] == modes and data["g_unit"] == unit
                and 0. <= data["tail_bound"] < 1e-10
                and math.isclose(data["tail_bound"], bound, rel_tol=1e-12),
                f"{key}: wrong snapshot, split or normalization")
        group = part.split("-")[0]
        targets = indices(manifest, part)
        slots = np.searchsorted(groups[group], targets)
        expected = np.asarray(manifest[group])[slots]
        rows = np.asarray(data["records"], dtype=float)
        require(rows.shape == (len(targets), 6) and np.isfinite(rows).all()
                and np.array_equal(rows[:, 0], targets + 1)
                and np.array_equal(rows[:, 2], expected[:, 3])
                and np.all(rows[:, 1] > 0.)
                and np.allclose(rows[:, 1], expected[:, 1], rtol=0., atol=1e-11)
                and np.all((rows[:, 1] < RADIUS) == (rows[:, 2] > 0)),
                f"{key}: changed target, distance, overlap count or vector")
        ref[group][slots] = rows[:, 3:]
    require(all(np.isfinite(v).all() for v in ref.values()), "incomplete Ewald reference")
    return ref


def save_samples(path, samples):
    """Column order is fixed by the one-based ID array in each cohort."""
    raw = json.dumps(samples, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    buf = io.BytesIO()
    with gzip.GzipFile(filename="", fileobj=buf, mode="wb", mtime=0, compresslevel=9) as stream:
        stream.write(raw)
    packet = buf.getvalue()
    if path.exists():
        require(path.read_bytes() == packet, "refusing to overwrite a different samples file")
    else:
        with path.open("xb") as stream:
            stream.write(packet)
    return dict(raw_sha256=sha(raw), gzip_sha256=sha(packet))


def reduce_close(initial, native, sample_path=None):
    catalogue = read_catalogue(initial)
    ids, mass, positions = catalogue
    require(np.all(mass == mass[0]), "unequal mass in fixed late catalogue")
    unit = G * math.fsum(mass) / BOX**2
    manifest_raw = (HERE / "targets.json").read_bytes()
    manifest = json.loads(manifest_raw)
    groups = geometry(manifest, positions)
    compact = compact_diagnostics(catalogue, manifest, groups["close"])
    inputs = {"initial.csv": SOURCE, "targets.json": sha(manifest_raw),
              "ewald.py": sha((LATE / "ewald.py").read_bytes()),
              "close_force.py": sha((HERE / "close_force.py").read_bytes())}
    refs = {a: reference(HERE / "logs", inputs, manifest, groups, a, unit) for a in (4, 6)}
    cohorts = {}
    for group, targets in groups.items():
        agreement = score(refs[4][group], refs[6][group], 2e-9)
        cohorts[group] = dict(count=len(targets), ewald=agreement, reference={})
    ready = all(c["ewald"]["passed"] for c in cohorts.values())
    result = dict(schema="openmhd-c1-close-accuracy-v1", source=SOURCE, binary=BINARY,
                  inputs=inputs, a=1., box=BOX, softening=EPSILON, spline_radius=RADIUS,
                  units="(km/s)^2/(Mpc/h)", g_unit=unit, compact=compact, cohorts=cohorts,
                  normalized_tail_bound={a: tail_bound(a, SPLITS[a]) for a in (4, 6)},
                  references_agree=ready, native_sha256={}, passed=False)
    if not ready:
        return result

    samples = {}
    for group, targets in groups.items():
        samples[group] = dict(ids=ids[targets].tolist(), native={},
                              ewald={str(a): refs[a][group].tolist() for a in (4, 6)})
    for side in SIDES:
        for shift in SHIFTS:
            key = f"{side}-{shift}"
            name = "eps010" if key == "512-origin" else key
            field, digest = capture(LATE / "logs", native, name, catalogue)
            result["native_sha256"][key] = digest
            for group, targets in groups.items():
                vectors = field[targets]
                samples[group]["native"][key] = vectors.tolist()
                for a in (4, 6):
                    cohorts[group]["reference"][f"{key}-a{a}"] = score(
                        vectors, refs[a][group], 0.05)
    result["passed"] = all(row["passed"] for c in cohorts.values()
                           for row in c["reference"].values())
    if sample_path is not None:
        payload = dict(schema="openmhd-c1-close-samples-v1", source=SOURCE, binary=BINARY,
                       targets_sha256=inputs["targets.json"], native_sha256=result["native_sha256"],
                       units=result["units"], cohorts=samples)
        result["samples"] = save_samples(sample_path, payload)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initial", type=Path)
    parser.add_argument("native", type=Path)
    parser.add_argument("--samples", type=Path, help="new gzip file of signed native and Ewald vectors")
    opts = parser.parse_args()
    report = reduce_close(opts.initial, opts.native, opts.samples)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(int(not report["passed"]))
