"""Reconstruct the live opposing impulses from the raw direct fields and accepted transfers."""
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PROJECTED = HERE.parent.parent
if (PROJECTED / "audit.py").is_file():
    sys.path.insert(0, str(PROJECTED))
import audit
from audit import LIMIT, add, diff, iso, mul, numbers, require, surface
import seam
import specific


def opposite(grid):
    result = []
    for i, j, *image in grid.faces:
        if any(image):
            axis = next(k for k, shift in enumerate(image) if shift)
            require(sum(map(abs, image)) == 1 and j-i == grid.n**axis * (grid.n-1),
                    "unexpected periodic image")
            result.append((i, j, axis))
    require(len(result) == 3*grid.n**2, "missing opposite cells")
    return result


def modify(cells, shifts):
    """Apply signed force changes supplied by each pair, in separate components."""
    field = [list(c.g) for c in cells]
    for i, j, k, shift in shifts:
        field[i][k] -= shift/cells[i].q[0]
        field[j][k] += shift/cells[j].q[0]
    return [cell._replace(g=tuple(g)) for cell, g in zip(cells, field)]


def half_difference(cells, i, j, k):
    left, right = cells[i], cells[j]
    return (left.q[0]*left.g[k] - right.q[0]*right.g[k])/2


def raw_momentum(opened, after, faces, dt):
    """Reconstruct without reading the adjusted endpoint momentum."""
    momentum = [add(c.q[1:4], iso.kinetic(c, dt, 1)[0]) for c in opened]
    for (i, j), (q, _, _) in faces.items():
        momentum[i] = diff(momentum[i], q[1:4])
        momentum[j] = add(momentum[j], q[1:4])
    result = []
    for p, c in zip(momentum, after):
        raw = add(p, mul(dt*c.q[0]/2, c.g))
        result.append(c._replace(q=(c.q[0], *raw, c.q[4])))
    return result


def closing(pairs, need, logged, x):
    require(need > LIMIT, "overshoot or unresolved target")
    solution = seam.bound(pairs, need)
    require(solution["verdict"] == "feasible", "insufficient closing capacity")
    require(0 < x <= 1 and len(logged) == 3
            and abs(logged[0]-need) < LIMIT and abs(logged[1]-solution["capacity"]) < LIMIT
            and abs(x-solution["factor"]) < LIMIT and logged[2] == x, "saving mismatch")
    return solution


def reconstruct(grid, before, after, prev, work, faces, logged, scale):
    pairs = opposite(grid)
    h = grid.dt/2
    opened = modify(before, [(i, j, k, half_difference(before, i, j, k)/2)
                             for i, j, k in pairs])
    raw = raw_momentum(opened, after, faces, grid.dt)
    required = (math.fsum(iso.kinetic(c, grid.dt, 1)[1] for c in opened)
                + math.fsum(iso.kinetic(c, grid.dt, -1)[1] for c in raw)
                - math.fsum(iso.face_work(faces, prev.phi, work.phi)))
    terms = [(raw[i].q[0], raw[i].q[k+1], raw[j].q[0], raw[j].q[k+1],
              h*half_difference(raw, i, j, k)) for i, j, k in pairs]
    found = closing(terms, required, logged, scale)
    end = modify(after, [(i, j, k, scale*seam.optimum(*term)[2]/h)
                         for (i, j, k), term in zip(pairs, terms)])
    heat, entropy, magnitude, changed = [], [], [], []
    for initial, adjusted, sign, measured in [(before, opened, 1, work.opening),
                                              (after, end, -1, work.closing)]:
        for c, a, energy in zip(initial, adjusted, measured):
            delta = energy-iso.kinetic(a, grid.dt, sign)[1]
            heat.append(delta)
            entropy.append(audit.thermal_kick(c, grid.volume, delta, sign == 1))
            magnitude.append(c.q[0]*h*math.hypot(*c.g))
            changed.append(c.q[0]*h*math.dist(c.g, a.g))
    released = math.fsum(work.face)
    agreement = abs(math.fsum(work.opening) + math.fsum(work.closing) - released)
    require(agreement < LIMIT, "actual work")
    step = dict(need=required, capacity=found["capacity"], factor=scale,
                min_margin=found["margin"], witness_error=found["error"], work_error=agreement,
                raw_impulse=math.fsum(magnitude), correction=math.fsum(changed),
                seam_mass=math.fsum(abs(faces[i, j][0][0]) for i, j, _ in pairs),
                heat=math.fsum(heat), entropy=math.fsum(entropy))
    return opened, end, step


def history(left, right, seed, spin, grid, trace):
    guide = seed == "guide"
    initial, info = iso.field.opening(left, spin+"-gravity", grid, guide)
    tag = ["LIVE_SEAM_V1", "live", seed, spin, "8", "32"]
    require(numbers(right, tag, 2) == (grid.dt, iso.EPS), "live header")
    prev = iso.work_frame(right, 0, grid)
    direct = iso.Direct(grid.n)
    before = initial
    rows = [iso.endpoints(initial, prev, grid, direct, 0, guide)]
    densities = [audit.contrast(initial)]
    scales = [surface.scales(cell.q) for cell in initial]
    balances = {key: [] for key in grid.regions}
    norms = {key: surface.scales(surface.state(initial, region, grid)["conserved"])
             for key, region in grid.regions.items()}
    steps = []
    for j, logged in enumerate(trace, 1):
        numbers(left, ["STEP", str(j)], 0)
        faces = {k[:2]: surface.transfer(numbers(left, ["F", *map(str, k)], 16), grid.dt)
                 for k in grid.faces}
        after = surface.frame(left, j, "gravity", grid=grid)
        x, = numbers(right, ["SCALE", str(j)], 1)
        work = iso.work_frame(right, j, grid)
        opening, closing_cells, step = reconstruct(grid, before, after, prev, work, faces, logged, x)
        body, row = iso.sources("kinetic", grid, opening, closing_cells, prev, work, faces, scales)
        steps.append(step)
        rows.append(dict(row, **iso.endpoints(after, work, grid, direct, j, guide)))
        densities.append(audit.contrast(after))
        for key, region in grid.regions.items():
            balances[key].append(surface.balance(region, before, after, body, faces, norms[key], grid))
        before, prev = after, work
    if len(steps) == grid.steps:
        for stream in (left, right):
            numbers(stream, ["END", str(grid.steps)], 0)
            require(not stream.read(1), "data past endpoint")
    entropy = [row["thermal"]["entropy"] for row in rows]
    thermal, failed = audit.verdict(steps, entropy)
    thermal.update(entropy=entropy, **{k: min(r["thermal"][k] for r in rows)
                                     for k in ("min_density", "min_pressure", "min_k")})
    force = {key: max(r["gravity"][key] for r in rows) for key in rows[0]["gravity"]}
    force.update(uniform_max=direct.uniform_max(grid.n), probes=direct.probes, epsilon=iso.EPS,
                 exact_pairs=grid.n**3*(grid.n**3-1)//2)
    parity = dict(rows[-1]["parity"])
    for key in ("max_midplane_error", "max_mean_drift"):
        parity[key] = max(r["parity"][key] for r in rows)
    summarize = surface.summarize if guide else iso.field.summarize
    regions = {k: summarize(v, initial, before, balances[k], grid) for k, v in grid.regions.items()}
    m0, inward = iso.sphere(initial, grid, True)
    m1, speed = iso.sphere(before, grid, False)
    sphere = dict(initial_mass=m0, initial_inward_acceleration=inward, final_mass=m1, final_inward_speed=speed)
    result = dict(energy=iso.accounting(rows[0], rows[1:]), gravity=force, parity=parity, regions=regions,
                  sphere=sphere, thermal=thermal, density_ratio=densities, steps=steps,
                  relative_field_rms=math.hypot(*parity["final_rms"])/surface.GUIDE,
                  max_cell_step_residual=max(r["max_cell_step_residual"] for r in rows[1:]),
                  impulse_distortion=math.fsum(r["correction"] for r in steps)
                                     / math.fsum(r["raw_impulse"] for r in steps),
                  initial_sha256=iso.spin_grid.fluid_digest((c.q, c.b) for c in initial), **info)
    iso.spin_grid.describe_regions(result, grid)
    result["budget"] = specific.decompose(regions["core"])
    return result, failed


def records(lines, completed):
    accepted, pending = [], None
    for line in lines:
        if line.startswith("saving "):
            require(pending is None, "two savings for one step")
            pending = tuple(map(float, line.split()[1:]))
        elif line.startswith("accepted "):
            require(pending is not None and line == f"accepted {len(accepted)+1}", "trace order")
            accepted.append(pending)
            pending = None
        elif completed:
            raise ValueError("unexpected solver output")
    require(len(accepted) <= 32 and (not completed or len(accepted) == 32 and pending is None),
            "trace length")
    return accepted


def run(seed, spin):
    log = Path("solver.txt")
    with log.open("xb") as out, Path("live.log").open("xb") as err:
        code = subprocess.run(["./solver", "--live-seam", seed, spin], stdout=out, stderr=err).returncode
    trace = Path("live.log").read_text().splitlines()
    accepted = records(trace, code == 0)
    grid = surface.Grid(8, 32, 1/256, cube=True)
    name = f"live-{seed}-{spin}"
    result = dict(name=name, code=code, trace=trace, accepted=len(accepted))
    if not accepted:
        return dict(result, failed=["no accepted steps"], passed=False)
    with Path("record.faces").open("rb") as a, Path("work.txt").open("rb") as b:
        left, right = iso.Native(a), iso.Native(b)
        row, failed = history(left, right, seed, spin, grid, accepted)
    if code == 0:
        lines = surface.link_stdout(log, name, row, prefix="isolated")
        failed.extend(iso.diagnostics(row, lines, grid, "face", seed, spin))
    else:
        failed.append(f"solver stopped after {len(accepted)} steps")
    return dict(result, **row, sha256=left.digest.hexdigest(), work_sha256=right.digest.hexdigest(),
                failed=failed, passed=not failed)


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), sort_keys=True, allow_nan=False, separators=(",", ":")))
