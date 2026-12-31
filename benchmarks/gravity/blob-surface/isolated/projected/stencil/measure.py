"""Audit the gas-stencil force against the unmodified isolated potential."""
import json
import math
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
PROJECTED = HERE.parent
if (PROJECTED / "audit.py").is_file():
    sys.path[:0] = [str(PROJECTED), str(PROJECTED / "opening/live")]
import check
from check import LIMIT, audit, iso, numbers, require, seam, specific, surface


def gradient(grid, potential):
    """Assemble by signed face drops, independently of the driver's array strides."""
    n = grid.n
    result = [[0.] * 3 for _ in potential]
    for i, j, *image in grid.faces:
        offset = [(j // n**k) % n - (i // n**k) % n + n*image[k] for k in range(3)]
        require(sum(map(abs, offset)) == 1, "invalid image neighbour")
        k = next(k for k in range(3) if offset[k])
        drop = (potential[i] - potential[j])*offset[k]*n/2
        result[i][k] += drop
        result[j][k] += drop
    return result


def error(cells, reference, i, j, k):
    return cells[i].g[k] - cells[j].g[k] - (reference[i][k] - reference[j][k])


def reduced(cells, i, j):
    return 1/(1/cells[i].q[0] + 1/cells[j].q[0])


def project(term, mismatch, x):
    """Project in relative velocity space. The nearest point to zero ends the interval."""
    m, p, n, q, u = term
    mu = 1/(1/m + 1/n)
    v = p/m - q/n
    end = sorted([0., v, v-u/mu])[1]
    require(math.isfinite(x) and x > 0 and (v == end or v*(v-mismatch) > 0),
            "invalid target or root")
    y = sorted([v, x*(v-mismatch), end])[1]
    return mu*(v-y), mu*(v*v-y*y)/2, int(y in (v, end))


def mismatch_terms(pairs, direct, actual, reference, h):
    def norm(cells):
        return math.fsum(reduced(cells, i, j) * (h*error(cells, reference, i, j, k))**2
                         for i, j, k in pairs)
    return norm(direct), norm(actual)


def reconstruct(grid, before, after, prev, work, faces, logged, x, mode, frac=0.):
    pairs, h = check.opposite(grid), grid.dt/2
    start, finish = gradient(grid, prev.phi), gradient(grid, work.phi)
    if mode == "live":
        opened, end, step = check.reconstruct(grid, before, after, prev, work, faces, logged, x)
        step.update(contacts=None)
    else:
        changes = []
        for i, j, k in pairs:
            if mode == "stencil":
                correction = reduced(before, i, j) * error(before, start, i, j, k)
            else:
                correction = frac * check.half_difference(before, i, j, k)
            cap = check.half_difference(before, i, j, k)
            require(min(cap, 0.)-LIMIT < correction < max(cap, 0.)+LIMIT, "opening reversal")
            changes.append((i, j, k, correction))
        opened = check.modify(before, changes)
        raw = check.raw_momentum(opened, after, faces, grid.dt)
        need = (math.fsum(iso.kinetic(c, grid.dt, 1)[1] for c in opened)
                + math.fsum(iso.kinetic(c, grid.dt, -1)[1] for c in raw)
                - math.fsum(iso.face_work(faces, prev.phi, work.phi)))
        terms = [(raw[i].q[0], raw[i].q[k+1], raw[j].q[0], raw[j].q[k+1],
                  h*check.half_difference(raw, i, j, k)) for i, j, k in pairs]
        bound = seam.bound(terms, need)
        require(need > LIMIT and bound["verdict"] == "feasible" and len(logged) == 3
                and abs(logged[0]-need) < LIMIT and abs(logged[1]-bound["capacity"]) < LIMIT
                and logged[2] == x, "saving or capacity")
        choices = [project(term, h*error(raw, finish, i, j, k), x)
                   for term, (i, j, k) in zip(terms, pairs)]
        end = check.modify(after, [(i, j, k, c[0]/h) for (i, j, k), c in zip(pairs, choices)])
        saving = math.fsum(c[1] for c in choices)
        heat, entropy, magnitude, changed = [], [], [], []
        for direct, adjusted, sign, measured in [(before, opened, 1, work.opening),
                                                  (after, end, -1, work.closing)]:
            for c, a, energy in zip(direct, adjusted, measured):
                delta = energy-iso.kinetic(a, grid.dt, sign)[1]
                heat.append(delta)
                entropy.append(audit.thermal_kick(c, grid.volume, delta, sign == 1))
                magnitude.append(c.q[0]*h*math.hypot(*c.g))
                changed.append(c.q[0]*h*math.dist(c.g, a.g))
        agreement = abs(math.fsum(work.opening) + math.fsum(work.closing) - math.fsum(work.face))
        require(agreement < LIMIT and abs(saving-need) < LIMIT, "projected work")
        step = dict(need=need, capacity=bound["capacity"], factor=x, min_margin=bound["margin"],
                    witness_error=abs(saving-need), work_error=agreement,
                    raw_impulse=math.fsum(magnitude), correction=math.fsum(changed),
                    seam_mass=math.fsum(abs(faces[i, j][0][0]) for i, j, _ in pairs),
                    heat=math.fsum(heat), entropy=math.fsum(entropy),
                    contacts=sum(c[2] for c in choices))
    a, b = mismatch_terms(pairs, before, opened, start, h)
    c, d = mismatch_terms(pairs, after, end, finish, h)
    if mode == "stencil":
        require(math.sqrt(b) < LIMIT, "opening gradient")
    step.update(raw_opening=a, actual_opening=b, raw_closing=c, actual_closing=d)
    return opened, end, step


def history(left, right, seed, spin, grid, trace, mode, frac=0.):
    guide = seed == "guide"
    initial, info = iso.field.opening(left, spin+"-gravity", grid, guide)
    tag = [mode.upper()+"_SEAM_V1", mode, seed, spin, str(grid.n), "32"]
    if mode == "joint":
        dt, eps, logged = numbers(right, tag, 3)
        require(dt == grid.dt and eps == iso.EPS and logged == frac, "joint header")
        frac = logged
    else:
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
        opening, closing_cells, step = reconstruct(grid, before, after, prev, work, faces, logged, x, mode, frac)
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
                  fraction=frac,
                  sphere=sphere, thermal=thermal, density_ratio=densities, steps=steps,
                  relative_field_rms=math.hypot(*parity["final_rms"])/surface.GUIDE,
                  max_cell_step_residual=max(r["max_cell_step_residual"] for r in rows[1:]),
                  impulse_distortion=math.fsum(r["correction"] for r in steps)
                                     / math.fsum(r["raw_impulse"] for r in steps),
                  initial_sha256=iso.spin_grid.fluid_digest((c.q, c.b) for c in initial), **info)
    iso.spin_grid.describe_regions(result, grid)
    result["budget"] = specific.decompose(regions["core"])
    return result, failed


def run(mode, seed, spin, n, frac=None):
    require(mode in ("live", "stencil", "joint") and n in ("8", "16")
            and (mode != "live" or n == "8"), "registered cases")
    args = ["./solver", "--"+mode+"-seam", seed, spin]
    if mode == "stencil":
        args.append(n)
    if mode == "joint":
        require(frac is not None, "joint fraction required")
        frac = float(frac)
        require(math.isfinite(frac) and 0. <= frac <= 1., "joint fraction range")
        args.extend([n, repr(frac)])
    log = Path("solver.txt")
    with log.open("xb") as out, Path("live.log").open("xb") as err:
        code = subprocess.run(args, stdout=out, stderr=err).returncode
    trace = Path("live.log").read_text().splitlines()
    accepted = check.records(trace, code == 0)
    grid = surface.Grid(int(n), 32, 1/256, cube=True)
    name = f"{mode}-{seed}-{spin}"
    result = dict(name=name, code=code, trace=trace, accepted=len(accepted))
    if not accepted:
        return dict(result, failed=["no accepted steps"], passed=False)
    with Path("record.faces").open("rb") as a, Path("work.txt").open("rb") as b:
        left, right = iso.Native(a), iso.Native(b)
        row, failed = history(left, right, seed, spin, grid, accepted, mode, frac or 0.)
    if code == 0:
        lines = surface.link_stdout(log, name, row, prefix="isolated")
        failed.extend(iso.diagnostics(row, lines, grid, "face", seed, spin))
    else:
        failed.append(f"solver stopped after {len(accepted)} steps")
    return dict(result, **row, sha256=left.digest.hexdigest(), work_sha256=right.digest.hexdigest(),
                failed=failed, passed=not failed)


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), sort_keys=True, allow_nan=False, separators=(",", ":")))
