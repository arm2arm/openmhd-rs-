#!/usr/bin/env python3
"""Replay the projected impulse against the raw forces, two Heun stages and gas states."""
import argparse
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if (HERE.parent / "isolated.py").exists():
    sys.path.insert(0, str(HERE.parent))
import isolated as iso
from isolated import LIMIT, add, diff, mul, numbers, require, surface


def root(a, b, c):
    """Independent monotone bracket on the registered contracting branch."""
    require(all(math.isfinite(x) for x in (a, b, c)) and a > 0 and b >= 0 and 0 < c <= 4*a+2*b,
            "unsupported closing work")
    low, high = 0., 2.
    for _ in range(60):
        x = (low+high)/2
        if x*(a*x+b) < c:
            low = x
        else:
            high = x
    return (low+high)/2


def check_scale(a, b, c, scale, closing):
    require(math.isfinite(closing) and math.isfinite(scale), "nonfinite closing kick")
    error = abs(scale-root(a, b, c))
    defect = max(abs(scale*(scale*a+b)-c), abs(closing-c))
    require(0 < scale <= 2 and error < LIMIT and defect < LIMIT, "closing projection")
    return error, defect


def thermal_kick(cell, volume, heat, opening):
    """Use actual recorded work minus kinetic work, with the appropriate exterior state."""
    m, *p, e = cell.q
    u = e - math.fsum(x*x for x in p)/(2*m) - volume*math.fsum(x*x for x in cell.b)/2
    start = u if opening else u-heat
    require(start > 0 and start+heat > 0, "kick pressure")
    return m*math.log1p(heat/start)/(iso.GAMMA-1)


def projection(before, after, prev, work, faces, grid, scale):
    h = grid.dt/2
    # Compute p* without using the final momentum or the logged multiplier.
    opened = [iso.kinetic(cell, grid.dt, 1) for cell in before]
    momenta = [add(cell.q[1:4], impulse) for cell, (impulse, _) in zip(before, opened)]
    mean = [(x+y)/2 for x, y in zip(prev.phi, work.phi)]
    transfers = []
    for (lo, hi), (q, _, _) in faces.items():
        momenta[lo] = diff(momenta[lo], q[1:4])
        momenta[hi] = add(momenta[hi], q[1:4])
        transfers.append(q[0]*(mean[lo]-mean[hi]))
    target = math.fsum(transfers) - math.fsum(energy for _, energy in opened)
    a = h*h/2*math.fsum(cell.q[0]*math.hypot(*cell.g)**2 for cell in after)
    b = h*math.fsum(x*y for p, cell in zip(momenta, after) for x, y in zip(p, cell.g))
    error, defect = check_scale(a, b, target, scale, math.fsum(work.closing))
    # Only the closing impulse uses the multiplier. Retain the raw g for the
    # independent gravity audit, the next opening kick and the norm below.
    scaled = [cell._replace(g=mul(scale, cell.g)) for cell in after]
    heat, entropy = [], []
    for i, (start, end) in enumerate(zip(before, scaled)):
        opening = work.opening[i] - opened[i][1]
        closing = work.closing[i] - iso.kinetic(end, grid.dt, -1)[1]
        heat.extend((opening, closing))
        entropy.extend((thermal_kick(start, grid.volume, opening, True),
                        thermal_kick(end, grid.volume, closing, False)))
    old = h*math.fsum(cell.q[0]*math.hypot(*cell.g) for cell in before)
    new = h*math.fsum(cell.q[0]*math.hypot(*cell.g) for cell in after)
    return scaled, dict(a=a, b=b, target=target, scale=scale, scale_error=error, work_error=defect,
                        impulse=old+new, correction=abs(scale-1)*new,
                        heat=math.fsum(heat), entropy=math.fsum(entropy))


def contrast(cells):
    masses = [c.q[0] for c in cells]
    return len(masses)*max(masses)/math.fsum(masses)


def verdict(history, entropy):
    changes = [y-x for x, y in zip(entropy, entropy[1:])]
    require(len(changes) == len(history) > 0 and all(math.isfinite(v) for v in entropy),
            "entropy history")
    heat = math.fsum(step["heat"] for step in history)
    kick = math.fsum(step["entropy"] for step in history)
    failed = []
    if min(changes) < -LIMIT:
        failed.append("full-step entropy loss")
    if not (abs(heat) < LIMIT and abs(kick) < LIMIT):
        failed.append("non-adiabatic kicks")
    return dict(change=entropy[-1]-entropy[0], min_step_change=min(changes),
                thermal_kick=heat, entropy_kick=kick), failed


def read(left, right, seed, spin, grid):
    guide = seed == "guide"
    initial, info = iso.field.opening(left, spin+"-gravity", grid, guide)
    tag = ["PROJECTED_V1", "projected", seed, spin, str(grid.n), str(grid.steps)]
    require(numbers(right, tag, 2) == (grid.dt, iso.EPS), "projected header")
    prev = iso.work_frame(right, 0, grid)
    direct = iso.Direct(grid.n)
    before = initial
    rows = [iso.endpoints(initial, prev, grid, direct, 0, guide)]
    densities = [contrast(initial)]
    scales = [surface.scales(cell.q) for cell in initial]
    balances = {key: [] for key in grid.regions}
    norms = {key: surface.scales(surface.state(initial, region, grid)["conserved"])
             for key, region in grid.regions.items()}
    history = []
    for step in range(1, grid.steps+1):
        numbers(left, ["STEP", str(step)], 0)
        faces = {key[:2]: surface.transfer(numbers(left, ["F", *map(str, key)], 16), grid.dt)
                 for key in grid.faces}
        after = surface.frame(left, step, "gravity", grid=grid)
        scale, = numbers(right, ["SCALE", str(step)], 1)
        work = iso.work_frame(right, step, grid)
        scaled, probe = projection(before, after, prev, work, faces, grid, scale)
        history.append(probe)
        body, row = iso.sources("kinetic", grid, before, scaled, prev, work, faces, scales)
        rows.append(dict(row, **iso.endpoints(after, work, grid, direct, step, guide)))
        densities.append(contrast(after))
        for key, region in grid.regions.items():
            balances[key].append(surface.balance(region, before, after, body, faces, norms[key], grid))
        before, prev = after, work
    for stream in (left, right):
        numbers(stream, ["END", str(grid.steps)], 0)
        require(not stream.read(1), "data after final marker")
    entropy = [r["thermal"]["entropy"] for r in rows]
    thermal, failed = verdict(history, entropy)
    thermal.update(entropy=entropy, **{k: min(r["thermal"][k] for r in rows)
                                     for k in ("min_density", "min_pressure", "min_k")})
    force = {key: max(r["gravity"][key] for r in rows) for key in rows[0]["gravity"]}
    force.update(uniform_max=direct.uniform_max(grid.n), probes=direct.probes, epsilon=iso.EPS,
                 all_target_steps=[0, grid.steps], exact_pairs=grid.n**3*(grid.n**3-1)//2)
    parity = dict(rows[-1]["parity"])
    for key in ("max_midplane_error", "max_mean_drift"):
        parity[key] = max(r["parity"][key] for r in rows)
    summarize = surface.summarize if guide else iso.field.summarize
    regions = {k: summarize(v, initial, before, balances[k], grid) for k, v in grid.regions.items()}
    m0, inward = iso.sphere(initial, grid, True)
    m1, speed = iso.sphere(before, grid, False)
    sphere = dict(initial_mass=m0, initial_inward_acceleration=inward, final_mass=m1, final_inward_speed=speed)
    result = dict(energy=iso.accounting(rows[0], rows[1:]), gravity=force, parity=parity, regions=regions,
                  sphere=sphere, thermal=thermal, density_ratio=densities, projection=history,
                  relative_field_rms=math.hypot(*parity["final_rms"])/surface.GUIDE,
                  max_cell_step_residual=max(r["max_cell_step_residual"] for r in rows[1:]),
                  impulse_distortion=math.fsum(r["correction"] for r in history)
                                     / math.fsum(r["impulse"] for r in history),
                  initial_sha256=iso.spin_grid.fluid_digest((c.q, c.b) for c in initial), **info)
    iso.spin_grid.describe_regions(result, grid)
    return result, failed


def reduce_case(seed, spin, n, steps, log, faces, work):
    grid = surface.Grid(n, steps, 1/(8*steps), cube=True)
    name = f"projected-{seed}-{spin}"
    with faces.open("rb") as a, work.open("rb") as b:
        left, right = iso.Native(a), iso.Native(b)
        row, failed = read(left, right, seed, spin, grid)
    lines = surface.link_stdout(log, name, row, prefix="isolated")
    failed.extend(iso.diagnostics(row, lines, grid, "projected", seed, spin))
    # Apply the same strict stepwise and cumulative energy limits as face work.
    failed.extend(k for k in iso.energy_failures("face", row["energy"]) if k not in failed)
    return dict(row, schema="blob-projected-v1", name=name, side=n, steps=steps,
                time=steps*grid.dt, dt=grid.dt, limit=LIMIT, sha256=left.digest.hexdigest(),
                work_sha256=right.digest.hexdigest(), failed=failed, passed=not failed)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("seed", choices=iso.SEEDS)
    cli.add_argument("spin", choices=iso.SPINS)
    cli.add_argument("n", type=int, choices=(8, 16))
    cli.add_argument("steps", type=int, choices=(32, 64))
    for arg in ("log", "faces", "work"):
        cli.add_argument(arg, type=Path)
    try:
        result = reduce_case(**vars(cli.parse_args()))
        print(json.dumps(result, sort_keys=True, allow_nan=False, separators=(",", ":")))
    except (ValueError, KeyError, TypeError, IndexError, OSError, ArithmeticError) as error:
        cli.exit(2, f"invalid projected history: {error}\n")
    sys.exit(0 if result["passed"] else 1)
