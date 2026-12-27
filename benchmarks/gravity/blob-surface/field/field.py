#!/usr/bin/env python3
"""Audit one rotating cloud, preserving the original guide-field reduction."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import struct
import sys

BASE = Path(__file__).resolve().parent.parent
if (BASE/"spin_grid.py").is_file():
    sys.path.insert(0, str(BASE))
import check_surface as surface
from check_surface import GUIDE, LIMIT, ZERO, add, diff, require
import spin
import spin_grid


FIXED = dict(box_length=1., gamma=5/3, pressure=.1, background_density=1.,
             density_amplitude=2., blob_radius=3/8, core_radius=3/16,
             gravitational_constant=1., scale_factor=1.)
SEED_LIMIT = 1e-14
DIV = ("div_cell_ls_rms", "div_face_mean_rms", "div_face_limited_rms")


def experiment(name, n, steps):
    require(steps == 32, "field comparison requires 32 steps")
    return spin_grid.experiment(name, n, steps)


def seed_data(cells, sign, grid, guide):
    """Compare every integral and recover gas pressure separately from total energy."""
    require(len(cells) == grid.n**3, "seed inventory")
    digest = sha256()
    pressure_error = integral_error = 0.
    for i, cell in enumerate(cells):
        require(cell.b == (0., 0., GUIDE if guide else 0.), f"initial field at {i}")
        expected = spin.initial(i, sign, grid)
        if not guide:
            expected = (*expected[:4], expected[4]-grid.volume*GUIDE**2/2)
        error = max(abs(x-y) for x, y in zip(expected, cell.q))
        mass, *momentum, energy = cell.q
        thermal = (energy-.5*math.hypot(*momentum)**2/mass)/grid.volume-.5*math.hypot(*cell.b)**2
        dp = abs((FIXED["gamma"]-1)*thermal-FIXED["pressure"])
        require(error < SEED_LIMIT and dp < SEED_LIMIT, f"rotating gas or pressure at {i}")
        pressure_error, integral_error = max(pressure_error, dp), max(integral_error, error)
        # Exact material integrals common to both fields. The legacy eight-value
        # digest includes magnetic energy and field, so it remains field-specific.
        digest.update(struct.pack(">4d", mass, *momentum))
    return dict(field_mode="guide" if guide else "zero", initial_hydro_sha256=digest.hexdigest(),
                max_initial_pressure_error=pressure_error, max_initial_integral_error=integral_error)


def opening(stream, name, grid, guide):
    tag = "BLOB_SPIN_V1" if guide else "BLOB_SPIN_ZERO_V1"
    expected = [tag, name, str(grid.n), str(grid.steps)]
    require(surface.numbers(stream, expected, 1) == (grid.dt,), "field clock")
    sense, case = name.split("-")
    # The stationary baseline in surface.frame assumes the old guide.
    # The full rotating seed check follows immediately, including pressure.
    cells = surface.frame(stream, 0, case, seed_check=lambda i, cell: None, grid=grid)
    return cells, seed_data(cells, 1 if sense == "plus" else -1, grid, guide)


def zero_frame(stream, step, case, grid):
    cells = surface.frame(stream, step, case, grid=grid)
    require(all(c.b == ZERO for c in cells), f"nonzero magnetic field at step {step}")
    return cells


def summarize(region, initial, final, rows, grid):
    """Same signed surface and owner-arm accounts, with undefined magnetic ratios."""
    start, end = (surface.state(frame, region, grid) for frame in (initial, final))
    require(all(v["peak_field"] == v["magnetic_energy"] == 0. for v in (start, end)), "zero-field endpoints")
    result = dict(initial=start, final=end, magnetic_energy_ratio=None, peak_field_ratio=None,
                  max_step_residual={key: max(row["error"][key] for row in rows)
                                     for key in rows[0]["error"]})
    for key in ("inward", "outward", "surface", "body", "face_torque", "arm_torque", "body_torque"):
        result[key] = add(*(row[key] for row in rows))
    scale = surface.scales(start["conserved"])
    angular = diff(end["angular"], start["angular"])
    torque = add(result["face_torque"], result["arm_torque"], result["body_torque"])
    delta = diff(end["conserved"], start["conserved"])
    result["cumulative_residual"] = dict(
        angular=math.dist(angular, torque)/scale[1],
        conserved=surface.discrepancy(delta, add(result["surface"], result["body"]), scale),
        mass=abs(delta[0]-math.fsum(result["inward"])+math.fsum(result["outward"]))/scale[0])
    return result


def zero_case(stream, name, grid):
    """Use the archived Heun, kick and torque operators on the unmodified zero-field records."""
    case = name.split("-")[1]
    initial, seed = opening(stream, name, grid, False)
    before = initial
    history = {key: [] for key in grid.regions}
    scale = {key: surface.scales(surface.state(initial, region, grid)["conserved"])
             for key, region in grid.regions.items()}
    worst = 0.
    for step in range(1, grid.steps+1):
        surface.numbers(stream, ["STEP", str(step)], 0)
        faces = {}
        for key in grid.faces:
            values = surface.numbers(stream, ["F", *map(str, key)], 16)
            faces[key[:2]] = surface.transfer(values, grid.dt)
        after = zero_frame(stream, step, case, grid)
        sources = [surface.kick_sources(a, b, grid.dt) for a, b in zip(before, after)]
        gains = sources.copy()
        for (lo, hi), (q, _, _) in faces.items():
            gains[lo], gains[hi] = diff(gains[lo], q), add(gains[hi], q)
        for i, (a, b) in enumerate(zip(before, after)):
            error = surface.discrepancy(diff(b.q, a.q), gains[i], surface.scales(initial[i].q))
            worst = max(worst, error)
        for key, region in grid.regions.items():
            history[key].append(surface.balance(region, before, after, sources, faces, scale[key], grid))
        before = after
    surface.numbers(stream, ["END", str(grid.steps)], 0)
    require(not stream.read(1), "data after final marker")
    regions = {k: summarize(v, initial, before, history[k], grid) for k, v in grid.regions.items()}
    sphere = dict(cells=len(grid.sphere), initial_mass=math.fsum(initial[i].q[0] for i in grid.sphere),
                  final_mass=math.fsum(before[i].q[0] for i in grid.sphere))
    return dict(max_cell_step_residual=worst, regions=regions, relative_field_rms=0., sphere=sphere,
                initial_sha256=spin_grid.fluid_digest((c.q, c.b) for c in initial), **seed)


def diagnostics(result, lines, name, grid):
    values = {k: float(v) for k, v in lines.items() if k != "case"}
    require(all(math.isfinite(x) for x in values.values()) and values["steps"] == grid.steps
            and values["side"] == grid.n and values["dt"] == grid.dt and values["time"] == 1/8
            and min(values["min_density"], values["min_pressure"]) > 0
            and all(values[k] == v for k, v in FIXED.items()), "clock, units or positivity")
    require(all(values[k] == 0. for k in ("guide_bz", "relative_field_rms", "relative_mean_drift", *DIV)),
            "nonzero magnetic diagnostic")
    failed = [k for k in ("relative_mass_error", "relative_momentum_error", "relative_kick_work_error",
                           "relative_energy_work_error") if not abs(values[k]) < LIMIT]
    if not result["max_cell_step_residual"] < LIMIT:
        failed.append("max_cell_step_residual")
    for key, region in result["regions"].items():
        for label in ("max_step_residual", "cumulative_residual"):
            failed.extend(f"{key}.{label}.{k}" for k, v in region[label].items() if not v < LIMIT)
    core = result["regions"]["core"]
    start, end = core["initial"], core["final"]
    require((1 if name.startswith("plus-") else -1)*start["lz"] > 0., "angular sign")
    result["core"] = dict(mass_ratio=end["mass"]/start["mass"], angular_ratio=end["lz"]/start["lz"],
                          specific_angular_ratio=end["lz"]/start["lz"]*start["mass"]/end["mass"],
                          magnetic_ratio=None, inward=math.fsum(core["inward"]),
                          outward=math.fsum(core["outward"]), polar_outward=core["outward"][2])
    result["measured"] = values
    return failed


def reduce_case(name, n, steps, log, faces, *, guide=False):
    grid = experiment(name, n, steps)
    if guide:
        result = spin_grid.reduce_case(name, n, steps, log, faces)
        with faces.open("rb") as stream:
            initial, seed = opening(spin_grid.NativeLedger(stream), name, grid, True)
        require(spin_grid.fluid_digest((c.q, c.b) for c in initial) == result["initial_sha256"],
                "guide opening changed between reads")
        return dict(result, **seed)
    with faces.open("rb") as stream:
        ledger = spin_grid.NativeLedger(stream)
        result = zero_case(ledger, name, grid)
    lines = surface.link_stdout(log, name, result, prefix="spin-zero")
    spin_grid.describe_regions(result, grid)
    failed = diagnostics(result, lines, name, grid)
    result.update(schema="blob-spin-grid-v1", name=name, side=n, steps=steps,
                  dt=grid.dt, time=steps*grid.dt, cells=n**3, faces_per_step=len(grid.faces),
                  sha256=ledger.digest.hexdigest(), limit=LIMIT, seed_absolute_limit=SEED_LIMIT,
                  stdout_relative_limit=1e-12, exposure_relative_limit=1e-12, passed=not failed, failed=failed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guide", action="store_true")
    parser.add_argument("name", choices=spin_grid.NAMES)
    parser.add_argument("side", type=int, choices=(8, 16))
    parser.add_argument("steps", type=int, choices=(32,))
    parser.add_argument("stdout", type=Path)
    parser.add_argument("faces", type=Path)
    args = parser.parse_args()
    output = reduce_case(args.name, args.side, args.steps, args.stdout, args.faces, guide=args.guide)
    print(json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False))
    raise SystemExit(int(not output["passed"]))
