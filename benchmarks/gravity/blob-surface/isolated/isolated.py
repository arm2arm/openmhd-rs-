#!/usr/bin/env python3
"""Audit one fixed periodic gas ledger with isolated, unscreened point gravity."""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import sys
from typing import NamedTuple

BASE = Path(__file__).resolve().parent.parent
if (BASE/"check_surface.py").is_file():
    sys.path[:0] = [str(BASE), str(BASE/"field")]
import check_surface as surface
from check_surface import GUIDE, LIMIT, ZERO, add, cross, diff, mul, numbers, require
import field
import spin
import spin_grid


EPS = 1/16
RADIUS = 2.8*EPS
GAMMA = 5/3
RULES, SEEDS, SPINS = ("kinetic", "face"), ("guide", "zero"), ("plus", "minus")


def experiment(rule, seed, sense, n):
    require(rule in RULES and seed in SEEDS and sense in SPINS and n in (8, 16), "isolated case")
    return field.experiment(sense+"-gravity", n, 32)


class Native(spin_grid.NativeLedger):
    """Hash the unmodified stream, retaining the native LF convention."""
    def readline(self):
        line = super().readline()
        require(line.endswith("\n") and "\r" not in line, "missing or malformed sidecar record")
        return line


class Work(NamedTuple):
    u: float
    phi: tuple
    opening: tuple
    closing: tuple
    face: tuple


def work_header(stream, rule, seed, sense, grid):
    tags = ["ISOLATED_V1", rule, seed, sense, str(grid.n), str(grid.steps)]
    require(numbers(stream, tags, 2) == (grid.dt, EPS), "work clock or softening")


def work_frame(stream, step, grid):
    count = grid.n**3
    pairs = str(count*(count-1)//2)
    head = stream.readline().split()
    require(len(head) == 7 and head[:2] == ["FRAME", str(step)]
            and head[4:] == [pairs, pairs, "0"], "exact isolated pair inventory")
    time, energy = map(float, head[2:4])
    require(time == step*grid.dt and math.isfinite(energy) and energy < 0., "work frame")
    row = Work(energy, *map(tuple, zip(*(numbers(stream, ["W", str(i)], 4) for i in range(count)))))
    require(max(row.phi) < 0., "isolated potential")
    if step == 0:
        require(not any(row.opening+row.closing+row.face), "work at initialization")
    return row


def spline(r):
    """Specific potential and inward acceleration coefficient for one unit mass.

    Shell mass is 32 s² [2(1−s)³ − max(1−2s,0)³] ds for s=r/(2.8 ε).
    Three Gauss nodes integrate both shell polynomials exactly on each piece.
    """
    require(math.isfinite(r) and r >= 0., "invalid separation")
    if r >= RADIUS:
        return -1/r, 1/r**3
    if not r:
        return -1/EPS, 32/(3*RADIUS**3)

    def integral(a, b, power):
        mid, h = (a+b)/2, (b-a)/2
        def value(t):
            return 32*t**power*(2*(1-t)**3-max(1-2*t, 0.)**3)
        d = h*math.sqrt(3/5)
        return h*(5*value(mid-d)+8*value(mid)+5*value(mid+d))/9

    x = r/RADIUS
    inner = integral(0., min(x, .5), 2)+integral(.5, max(x, .5), 2)
    outer = integral(min(x, .5), .5, 1)+integral(max(x, .5), 1., 1)
    return -inner/r-outer/RADIUS, inner/r**3


class Direct:
    """Precompute the isolated kernel on distinct signed lattice displacements."""
    def __init__(self, n):
        stride = 2*n
        def code(x, y, z):
            return x+stride*(y+stride*z)
        self.ids = [code(*surface.coordinates(i, n)) for i in range(n**3)]
        # A stride of 2n prevents a carry between any two signed offsets.
        self.table = [None]*(2*self.ids[-1]+1)
        @lru_cache(None)
        def kernel(square):
            return spline(math.sqrt(square)/n)
        offsets = range(1-n, n)
        for z in offsets:
            for y in offsets:
                for x in offsets:
                    if x or y or z:
                        p, f = kernel(x*x+y*y+z*z)
                        self.table[code(x, y, z)] = (p, x*f/n, y*f/n, z*f/n)
        m = n//2-1
        group = [(0, 0, 0), (m, m, m), (0, m, m), (m, 0, m), (m, m, 0)]
        self.probes = [x+n*(y+n*z) for x, y, z in group]
        self.probes += [n**3-1-i for i in self.probes]

    def at(self, i, masses):
        label = self.ids[i]
        potential, ax, ay, az = [], [], [], []
        for source, mass in zip(self.ids, masses):
            if source == label:
                continue
            p, x, y, z = self.table[source-label]
            potential.append(mass*p)
            ax.append(mass*x)
            ay.append(mass*y)
            az.append(mass*z)
        return math.fsum(potential), (math.fsum(ax), math.fsum(ay), math.fsum(az))

    def uniform_max(self, n):
        # Reflection and permutation of a uniform cube preserve the force norm.
        masses = [1/n**3]*n**3
        return max(math.hypot(*self.at(x+n*(y+n*z), masses)[1])
                   for x in range(n//2) for y in range(x+1) for z in range(y+1))


def gravity(cells, work, grid, direct, all_targets):
    mass = [cell.q[0] for cell in cells]
    forces = [mul(m, c.g) for m, c in zip(mass, cells)]
    torque = add(*(cross(r, f) for r, f in zip(grid.arms, forces)))
    identity = math.fsum(m*p for m, p in zip(mass, work.phi))/2-work.u
    targets = range(len(cells)) if all_targets else direct.probes
    potential = acceleration = 0.
    for i in targets:
        phi, g = direct.at(i, mass)
        potential = max(potential, abs(phi-work.phi[i]))
        acceleration = max(acceleration, max(map(abs, diff(g, cells[i].g))))
    return dict(max_net_force=math.hypot(*add(*forces)), max_net_torque=math.hypot(*torque),
                max_energy_identity=abs(identity), max_direct_potential_error=potential,
                max_direct_acceleration_error=acceleration)


def thermal(cells, volume):
    density, pressure, entropy = [], [], []
    for c in cells:
        m, *p, e = c.q
        rho = m/volume
        internal = e-math.fsum(q*q for q in p)/(2*m)-volume*math.fsum(q*q for q in c.b)/2
        value = (GAMMA-1)*internal/volume
        require(0 < rho < math.inf and 0 < value < math.inf, "nonpositive thermal state")
        density.append(rho)
        pressure.append(value)
        entropy.append(value/rho**GAMMA)
    # Integrated entropy in units with specific gas constant one.
    total = math.fsum(c.q[0]*math.log(k) for c, k in zip(cells, entropy))/(GAMMA-1)
    return dict(min_density=min(density), min_pressure=min(pressure), min_k=min(entropy), entropy=total)


def parity(cells, grid, guide):
    plane = grid.n**2
    worst = 0.
    for i in range(len(cells)//2):
        j = i % plane+(grid.n-1-i//plane)*plane
        x, y, z = cells[j].b
        worst = max(worst, math.dist(cells[i].b, (-x, -y, z)))
    ref = (0., 0., GUIDE if guide else 0.)
    mean = mul(grid.volume, add(*(c.b for c in cells)))
    rms = [math.sqrt(math.fsum((c.b[k]-ref[k])**2 for c in cells)*grid.volume) for k in range(3)]
    return dict(max_midplane_error=worst, max_mean_drift=math.dist(mean, ref)/GUIDE,
                final_mean=mean, final_rms=rms)


def traction(cells, grid):
    """Torque on the centred cube from B_normal B − |B|² n/2 in the outward chart."""
    core = grid.regions["core"]
    tension, pressure = [[], [], []], [[], [], []]
    for lo, hi, *_ in grid.faces:
        if (lo in core) == (hi in core):
            continue
        axis = next(k for k in range(3) if grid.arms[lo][k] != grid.arms[hi][k])
        sign = 1 if lo in core else -1
        b = mul(.5, add(cells[lo].b, cells[hi].b))
        arm = mul(.5, add(grid.arms[lo], grid.arms[hi]))
        normal = tuple(sign if k == axis else 0 for k in range(3))
        tension[axis].append(sign*b[axis]*cross(arm, b)[2]/grid.n**2)
        pressure[axis].append(-.5*math.hypot(*b)**2*cross(arm, normal)[2]/grid.n**2)
    return [math.fsum(row) for row in tension], [math.fsum(row) for row in pressure]


def maxwell(initial, first, grid, sign, guide):
    """Compare two accepted frames with the initial continuum derivative and midpoint sum."""
    a, radius, bz = 1/8, 3/8, GUIDE if guide else 0.
    factor = -4*sign*a*bz**2/radius**2
    integral = (1-a*a/radius**2)*8*a**4/3-112*a**6/(45*radius**2)
    analytic = factor*integral
    coords = [(j+.5)/grid.n-a for j in range(grid.n//4)]
    midpoint = factor*math.fsum((x*x+y*y)*(1-(x*x+y*y+a*a)/radius**2)
                                for x in coords for y in coords)/grid.n**2
    t0, p0 = traction(initial, grid)
    t1, p1 = traction(first, grid)
    start, stop = math.fsum(t0+p0), math.fsum(t1+p1)
    slope = (stop-start)/grid.dt
    return dict(initial=start, first=stop, slope=slope, analytic=analytic, midpoint=midpoint,
                error=slope-analytic, midpoint_error=slope-midpoint,
                tension_slope=mul(1/grid.dt, diff(t1, t0)),
                pressure_slope=mul(1/grid.dt, diff(p1, p0)))


def face_work(faces, before, after):
    """Split the work of each accepted lo→hi mass equally between its two owners."""
    mean = [(a+b)/2 for a, b in zip(before, after)]
    local = [0.]*len(mean)
    for (lo, hi), (q, _, _) in faces.items():
        work = q[0]*(mean[lo]-mean[hi])/2
        local[lo] += work
        local[hi] += work
    return local


def kinetic(cell, dt, sign):
    """Momentum and midpoint work. Undo the closing half kick from the endpoint."""
    mass, *momentum, _ = cell.q
    impulse = mul(mass*dt/2, cell.g)
    work = math.fsum(d*(p+sign*d/2) for d, p in zip(impulse, momentum))/mass
    return impulse, work


def sources(rule, grid, before, after, prev, work, faces, scales):
    """Reconstruct both possible work rules independently of the reported kick energies."""
    local = face_work(faces, prev.phi, work.phi)
    result, kinetic_work, corrections, kick_entropy = [], [], [], []
    worst = 0.
    for i, (a, b) in enumerate(zip(before, after)):
        left, op = kinetic(a, grid.dt, 1)
        right, cl = kinetic(b, grid.dt, -1)
        kinetic_work.append(op+cl)
        closing = cl if rule == "kinetic" else local[i]-op
        # Only the closing energy increment can differ from kinetic work.
        delta = closing-cl
        corrections.append(delta)
        m, *p, e = b.q
        thermal_after = e-math.fsum(q*q for q in p)/(2*m)-grid.volume*math.fsum(q*q for q in b.b)/2
        require(thermal_after > 0 and thermal_after-delta > 0, "nonpositive energy across closing kick")
        kick_entropy.append(-m*math.log1p(-delta/thermal_after)/(GAMMA-1))
        worst = max(worst, max(abs(work.opening[i]-op), abs(work.closing[i]-closing),
                               abs(work.face[i]-local[i]))/scales[i][4])
        result.append((0., *add(left, right), op+closing))
    flows = result.copy()
    for (lo, hi), (q, _, _) in faces.items():
        flows[lo], flows[hi] = diff(flows[lo], q), add(flows[hi], q)
    cell_error = max(surface.discrepancy(diff(b.q, a.q), flows[i], scales[i])
                     for i, (a, b) in enumerate(zip(before, after)))
    seam = math.fsum(faces[(lo, hi)][0][0]*((prev.phi[lo]+work.phi[lo])-(prev.phi[hi]+work.phi[hi]))/2
                     for lo, hi, *image in grid.faces if any(image))
    row = dict(opening=math.fsum(work.opening), closing=math.fsum(work.closing), seam_work=seam,
               kinetic_work=math.fsum(kinetic_work), face_work=math.fsum(local),
               thermal_kick=math.fsum(corrections), entropy_kick=math.fsum(kick_entropy),
               min_pressure_kick=min(corrections)*(GAMMA-1)/grid.volume,
               max_pressure_kick=max(corrections)*(GAMMA-1)/grid.volume,
               max_local_work_error=worst, max_cell_step_residual=cell_error)
    return result, row


def accounting(start, rows):
    """Always retain the signed gas-plus-binding defect, including the kinetic case."""
    gas0, u0 = start["total"][4], start["u"]
    mass0, *momentum0, _ = start["total"]
    prev, supplied, face = start, 0., 0.
    metrics = {}
    def peak(key, value):
        metrics[key] = max(metrics.get(key, 0.), abs(value))
    for row in rows:
        mass, *momentum, gas = row["total"]
        added = row["opening"]+row["closing"]
        supplied += added
        face += row["face_work"]
        du = row["u"]-prev["u"]
        dg = gas-prev["total"][4]
        defect = math.fsum((gas, -gas0, row["u"], -u0))
        peak("max_abs_step_defect", dg+du)
        peak("max_abs_defect", defect)
        peak("max_local_work_error", row["max_local_work_error"])
        peak("max_face_identity_error", row["face_work"]+du)
        peak("max_face_identity_error", face+row["u"]-u0)
        peak("max_gas_work_error", (dg-added)/gas0)
        peak("max_gas_work_error", (gas-gas0-supplied)/gas0)
        peak("max_mass_error", (mass-mass0)/mass0)
        peak("max_momentum_error", math.dist(momentum, momentum0)/(mass0*surface.SOUND))
        prev = row
    return dict(initial_gas=gas0, final_gas=gas, initial_u=u0, final_u=prev["u"],
                initial_total=gas0+u0, final_total=gas+prev["u"], last_defect=defect,
                work=supplied, kinetic_work=math.fsum(r["kinetic_work"] for r in rows),
                face_work=face, seam_work=math.fsum(r["seam_work"] for r in rows), **metrics)


def energy_failures(rule, energy):
    checks = ["max_local_work_error", "max_face_identity_error", "max_gas_work_error",
              "max_mass_error", "max_momentum_error"]
    if rule == "face":
        checks.extend(("max_abs_step_defect", "max_abs_defect"))
    return ["energy."+k for k in checks if not energy[k] < LIMIT]


def endpoints(cells, work, grid, direct, step, guide):
    if not guide:
        require(all(c.b == ZERO for c in cells), "nonzero magnetic field")
    return dict(total=add(*(c.q for c in cells)), u=work.u,
                gravity=gravity(cells, work, grid, direct, step in (0, grid.steps)),
                thermal=thermal(cells, grid.volume), parity=parity(cells, grid, guide))


def sphere(cells, grid, force):
    mass = math.fsum(cells[i].q[0] for i in grid.sphere)
    terms = []
    for i in grid.sphere:
        cell, r = cells[i], grid.arms[i]
        vector = mul(cell.q[0], cell.g) if force else cell.q[1:4]
        terms.append(-math.fsum(x*y for x, y in zip(r, vector))/math.hypot(*r))
    return mass, math.fsum(terms)/mass


def ledgers(rule, seed, sense, grid, surface_stream, work_stream):
    guide, sign = seed == "guide", 1 if sense == "plus" else -1
    initial, seed_info = field.opening(surface_stream, sense+"-gravity", grid, guide)
    work_header(work_stream, rule, seed, sense, grid)
    prev = work_frame(work_stream, 0, grid)
    direct = Direct(grid.n)
    before = initial
    rows = [endpoints(initial, prev, grid, direct, 0, guide)]
    scales = [surface.scales(cell.q) for cell in initial]
    history = {key: [] for key in grid.regions}
    norms = {k: surface.scales(surface.state(initial, region, grid)["conserved"])
             for k, region in grid.regions.items()}
    for step in range(1, grid.steps+1):
        numbers(surface_stream, ["STEP", str(step)], 0)
        faces = {}
        for key in grid.faces:
            values = numbers(surface_stream, ["F", *map(str, key)], 16)
            faces[key[:2]] = surface.transfer(values, grid.dt)
        after = surface.frame(surface_stream, step, "gravity", grid=grid)
        work = work_frame(work_stream, step, grid)
        if step == 1:
            torque = maxwell(initial, after, grid, sign, guide)
        body, row = sources(rule, grid, before, after, prev, work, faces, scales)
        rows.append(dict(row, **endpoints(after, work, grid, direct, step, guide)))
        for key, region in grid.regions.items():
            history[key].append(surface.balance(region, before, after, body, faces, norms[key], grid))
        before, prev = after, work
    for stream in (surface_stream, work_stream):
        numbers(stream, ["END", str(grid.steps)], 0)
        require(not stream.read(1), "data after final marker")
    summarize = surface.summarize if guide else field.summarize
    regions = {k: summarize(v, initial, before, history[k], grid) for k, v in grid.regions.items()}
    initial_mass, inward = sphere(initial, grid, True)
    final_mass, speed = sphere(before, grid, False)
    sphere_data = dict(cells=len(grid.sphere), initial_mass=initial_mass, final_mass=final_mass,
                       initial_inward_acceleration=inward, final_inward_speed=speed)
    force = {key: max(row["gravity"][key] for row in rows) for key in rows[0]["gravity"]}
    force.update(probes=direct.probes, all_target_steps=[0, grid.steps], uniform_max=direct.uniform_max(grid.n),
                 exact_pairs=grid.n**3*(grid.n**3-1)//2, epsilon=EPS, support=RADIUS)
    symmetry = {key: max(row["parity"][key] for row in rows) for key in ("max_midplane_error", "max_mean_drift")}
    symmetry["final_rms"] = rows[-1]["parity"]["final_rms"]
    symmetry["final_mean"] = rows[-1]["parity"]["final_mean"]
    heat = {key: min(row["thermal"][key] for row in rows) for key in ("min_pressure", "min_density", "min_k")}
    entropy = [row["thermal"]["entropy"] for row in rows]
    changes = [y-x for x, y in zip(entropy, entropy[1:])]
    heat.update(initial_entropy=entropy[0], final_entropy=entropy[-1], change=entropy[-1]-entropy[0],
                min_step_change=min(changes), step_changes=changes,
                thermal_kick=math.fsum(r["thermal_kick"] for r in rows[1:]),
                entropy_kick=math.fsum(r["entropy_kick"] for r in rows[1:]),
                min_pressure_kick=min(r["min_pressure_kick"] for r in rows[1:]),
                max_pressure_kick=max(r["max_pressure_kick"] for r in rows[1:]))
    result = dict(max_cell_step_residual=max(row["max_cell_step_residual"] for row in rows[1:]),
                  regions=regions, relative_field_rms=math.hypot(*symmetry["final_rms"])/GUIDE,
                  sphere=sphere_data, gravity=force, energy=accounting(rows[0], rows[1:]),
                  thermal=heat, parity=symmetry, maxwell=torque,
                  initial_sha256=spin_grid.fluid_digest((c.q, c.b) for c in initial), **seed_info)
    spin_grid.describe_regions(result, grid)
    return result


def diagnostics(result, lines, grid, rule, seed, sense):
    keys = set(field.FIXED) | set(field.DIV) | {
        "case", "side", "steps", "time", "dt", "uniform_acceleration", "initial_core_inward_acceleration",
        "initial_core_mass", "core_mass", "core_inward_speed", "min_density", "min_pressure",
        "relative_mass_error", "relative_momentum_error", "relative_energy_work_error",
        "relative_kick_work_error", "energy_work", "guide_bz", "relative_mean_drift", "relative_field_rms"}
    require(lines.keys() == keys, "solver metric inventory")
    if seed == "guide":
        failed = spin.diagnostics(result, lines, 1 if sense == "plus" else -1, sense, grid)
    else:
        failed = field.diagnostics(result, lines, sense+"-gravity", grid)
    measured = result["measured"]
    require(measured["uniform_acceleration"] > 0 and all(measured[k] == v for k, v in field.FIXED.items())
            and all(measured[k] >= 0. for k in field.DIV), "parameters or divergence")
    links = dict(uniform_acceleration=result["gravity"]["uniform_max"],
                 initial_core_inward_acceleration=result["sphere"]["initial_inward_acceleration"],
                 core_inward_speed=result["sphere"]["final_inward_speed"],
                 energy_work=result["energy"]["work"])
    require(all(abs(measured[k]-v) < LIMIT for k, v in links.items()), "stdout gravity or work")
    failed.extend("gravity."+k for k, v in result["gravity"].items() if k.startswith("max_") and not v < LIMIT)
    failed.extend(energy_failures(rule, result["energy"]))
    if not result["parity"]["max_mean_drift"] < LIMIT:
        failed.append("parity.max_mean_drift")
    return failed


def reduce_case(rule, seed, sense, n, log, faces, work):
    grid = experiment(rule, seed, sense, n)
    name = f"{rule}-{seed}-{sense}"
    with faces.open("rb") as a, work.open("rb") as b:
        left, right = Native(a), Native(b)
        result = ledgers(rule, seed, sense, grid, left, right)
    lines = surface.link_stdout(log, name, result, prefix="isolated")
    failed = diagnostics(result, lines, grid, rule, seed, sense)
    result.update(schema="blob-isolated-v1", name=name, rule=rule, spin=sense, side=n, steps=grid.steps,
                  dt=grid.dt, time=grid.steps*grid.dt, cells=n**3, faces_per_step=len(grid.faces),
                  sha256=left.digest.hexdigest(), work_sha256=right.digest.hexdigest(),
                  limit=LIMIT, seed_absolute_limit=field.SEED_LIMIT,
                  stdout_relative_limit=1e-12, exposure_relative_limit=1e-12,
                  passed=not failed, failed=failed)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rule", choices=RULES)
    parser.add_argument("field", choices=SEEDS)
    parser.add_argument("spin", choices=SPINS)
    parser.add_argument("side", type=int, choices=(8, 16))
    parser.add_argument("stdout", type=Path)
    parser.add_argument("faces", type=Path)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    output = reduce_case(args.rule, args.field, args.spin, args.side, args.stdout, args.faces, args.work)
    print(json.dumps(output, sort_keys=True, separators=(",", ":"), allow_nan=False))
    raise SystemExit(int(not output["passed"]))
