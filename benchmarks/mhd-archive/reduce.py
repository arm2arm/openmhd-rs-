"""Post hoc diagnostics from the archived C03 and gravity runs. No new gates."""

import gzip
import hashlib
import io
import json
import math
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PINS = json.loads((HERE / "inputs.json").read_text())
MESHES = ("ct128_restricted", "fixed", "rigid")


def archived(name):
    data = (ROOT / name).read_bytes()
    if hashlib.sha256(data).hexdigest() != PINS[name]:
        raise ValueError(f"{name} differs from the archived input")
    return data


def radial_samples(plane):
    """Bilinear samples at cell centres along 360 rays, eight samples per cell."""
    n = len(plane)
    if plane.shape != (n, n) or not np.isfinite(plane).all():
        raise ValueError("expected a finite square plane")
    theta = np.deg2rad(np.arange(360))[:, None]
    radius = np.arange(4 * (n - 1) + 1) / 8
    x = (n - 1) / 2 + np.cos(theta) * radius
    z = (n - 1) / 2 + np.sin(theta) * radius
    i, j = (a.astype(int).clip(0, n - 2) for a in (x, z))
    samples = sum(
        plane[j + dz, i + dx] * (1 - abs(x - i - dx)) * (1 - abs(z - j - dz))
        for dx in (0, 1) for dz in (0, 1)
    )
    return radius / n, samples


def contour(r, samples, level):
    """One descending crossing per ray. Never fill gaps or average partial arcs."""
    above = samples >= level
    crossings = above[:, :-1] & ~above[:, 1:]
    valid = (crossings.sum(axis=1) == 1) & ~above[:, -1]
    result = {"rays_with_unique_outer_crossing": int(valid.sum())}
    if not valid.all():
        return result, None
    ray, k = np.nonzero(crossings)
    a, b = samples[ray, k], samples[ray, k + 1]
    radii = r[k] + (r[k + 1] - r[k]) * (a - level) / (a - b)
    result.update(
        parallel=radii[[45, 225]].mean(),
        perpendicular=radii[[135, 315]].mean(),
        mean=radii.mean(),
        max_opposite_gap=abs(radii[:180] - radii[180:]).max(),
    )
    return result, radii


def planes():
    data = archived("docs/images/c03_recovery_20261212/drift/planes.npz")
    with np.load(io.BytesIO(data), allow_pickle=False) as archive:
        if archive["profile"].item() != "drift":
            raise ValueError("expected the paired Drift extraction")
        blast = archive["blast_dens"]
        if blast.shape != (3, 64, 64):
            raise ValueError("expected three 64² planes")
        vortex = {}
        for field in ("dens", "Bcc1", "mom1"):
            ct, fixed, rigid = archive["vortex_" + field]
            scale = abs(ct).sum()
            vortex[field] = {
                "fixed_vs_ct": abs(fixed - ct).sum() / scale,
                "rigid_vs_ct": abs(rigid - ct).sum() / scale,
                "rigid_vs_fixed": abs(rigid - fixed).sum() / scale,
            }

    profiles = [radial_samples(plane) for plane in blast]
    fronts = {}
    for level in (1.025, 1.05, 1.075):
        rows = {}
        for mesh, (r, samples) in zip(MESHES, profiles):
            rows[mesh], radii = contour(r, samples, level)
            if mesh == MESHES[0]:
                reference = radii
            elif radii is not None and reference is not None:
                gap = abs(radii - reference)
                rows[mesh].update(mean_abs_vs_ct=gap.mean(), max_abs_vs_ct=gap.max())
        fronts[str(level)] = rows
    return {"blast_density_contours": fronts, "vortex_plane_normalized_l1": vortex}


def slab(data):
    """Recover mass drift and bound the normalized field-density mismatch."""
    rows = [line.split() for line in data.decode().splitlines()]
    steps = int(rows[0][5])
    budgets = [row for row in rows if row[0] == "BUDGET"]
    errors = [row for row in rows if row[0] == "ERROR"]
    if ([int(row[1]) for row in budgets] != list(range(steps + 1))
            or int(errors[-1][1]) != steps or rows[-1] != ["END", str(steps)]):
        raise ValueError("incomplete collapse history")
    density, field = map(float, (errors[-1][3], errors[-1][6]))
    return {
        "max_relative_mass_drift": max(float(row[7]) for row in budgets),
        "max_momentum_component_drift_over_mass": max(float(row[6]) for row in budgets),
        "normalized_flux_freezing_defect_range": [abs(field - density), field + density],
    }


def guide_energy(data):
    """Fractional magnetic-energy change around the uniform guide field."""
    row = dict(line.split() for line in data.decode().splitlines())
    rms = float(row["relative_field_rms"])
    drift = float(row["relative_mean_drift"])
    return {"fractional_magnetic_energy_change_range": [rms**2 - 2 * drift, rms**2 + 2 * drift]}


def cloud_frames(data, case):
    rows = gzip.decompress(data).decode().splitlines()
    if rows[0] != f"case {case}" or "metric unmagnetized_hlld 1" not in rows:
        raise ValueError("incorrect cloud case")
    times, cells = [], []
    for line in rows:
        tag, *parts = line.split()
        if tag == "frame":
            if int(parts[0]) != len(cells):
                raise ValueError("incomplete frame sequence")
            times.append(float(parts[1]))
            cells.append([])
        if tag == "cell":
            if int(parts[0]) != len(cells[-1]):
                raise ValueError("nonconsecutive owner ids")
            cells[-1].append(list(map(float, parts[1:])))
    rows = np.asarray(cells)
    if rows.shape != (25, 100, 14) or not np.isfinite(rows).all():
        raise ValueError("incomplete cloud trajectory")
    return np.asarray(times), rows


def cube(rows, half_width):
    """Intersect constant rectangular cells with a fixed cube and its six faces."""
    center, half = rows[:, :3], rows[:, 3:6] / 2
    rho, velocity = rows[:, 8], rows[:, 11:14]
    lower, upper = center - half, center + half
    widths = (np.minimum(upper, half_width) - np.maximum(lower, -half_width)).clip(min=0)
    mass = math.fsum(rho * widths.prod(axis=1))
    incoming = outgoing = 0.0
    for axis in range(3):
        area = np.delete(widths, axis, axis=1).prod(axis=1)
        for sign in (-1, 1):
            face = sign * half_width
            cuts = (lower[:, axis] < face) & (face < upper[:, axis])
            if not math.isclose(math.fsum(area[cuts]), (2 * half_width) ** 2, rel_tol=1e-12):
                raise ValueError("ambiguous or incomplete face coverage")
            flux = sign * velocity[cuts, axis] * rho[cuts] * area[cuts]
            outgoing += math.fsum(flux.clip(min=0))
            incoming += math.fsum((-flux).clip(min=0))
    return mass, incoming, outgoing


def angular_momentum(rows):
    moments = np.cross(rows[:, :3], rows[:, 11:14]) * rows[:, 7:8]
    return [math.fsum(axis) for axis in moments.T]


def cloud_summary(times, rows):
    angular = [angular_momentum(frame) for frame in rows]
    result = {
        "final_angular_momentum": angular[-1],
        "max_angular_momentum_norm": max(math.hypot(*v) for v in angular),
        "cubes": {},
    }
    for radius in (0.5, 1.0):
        mass, inward, outward = np.array([cube(frame, radius) for frame in rows]).T

        def integral(rate):
            return math.fsum(np.diff(times) * (rate[1:] + rate[:-1]) / 2)

        gain = mass[-1] - mass[0]
        accreted, expelled = integral(inward), integral(outward)
        result["cubes"][str(radius)] = dict(
            mass_change=gain,
            sampled_mass_decreases=math.fsum((-np.diff(mass)).clip(min=0)),
            sampled_mass_increases=math.fsum(np.diff(mass).clip(min=0)),
            integrated_inward=accreted,
            integrated_outward=expelled,
            mass_balance_residual=gain - accreted + expelled,
        )
    return result


def reduce_archive():
    clouds, guide = {}, {}
    for case in ("gravity", "control"):
        times, rows = cloud_frames(archived(
            f"benchmarks/gravity/gas-blob-moving-100/evidence/20261211-one-tff/{case}/stdout.txt.gz"
        ), case)
        if case == "gravity":
            initial, schedule = rows[0], times
        elif not np.array_equal(rows[0], initial) or not np.array_equal(times, schedule):
            raise ValueError("cloud pair has unmatched initial cells or times")
        clouds[case] = cloud_summary(times, rows)
        guide[case] = guide_energy(archived(
            f"benchmarks/gravity/gas-blob/evidence/magnetic-20261211/magnetic-{case}.txt"
        ))
    return {
        "c03_drift": planes(),
        "unmagnetized_cloud": clouds,
        "magnetized_fixed_blob": guide,
        "magnetized_slab": {
            Path(path).stem: slab(archived(path)) for path in PINS if path.endswith(".log")
        },
    }


if __name__ == "__main__":
    print(json.dumps(reduce_archive(), indent=2, allow_nan=False))
