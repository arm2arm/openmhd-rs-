"""Variable-mass element diagnostics independent of the Rust iteration."""
from dataclasses import dataclass
from math import fsum, isfinite, log, log1p
from pathlib import Path
import subprocess

from audit import strain
import balance
from piece import GAMMA, State, TOL, check, observed
from solver import traction


@dataclass
class Mesh:
    old: list
    new: list
    mass: list
    pressure: list
    heat: list
    ratio: list
    iterations: int
    delta: float


def solve(n, rate, old, proposals):
    with Path("node.in").open("w") as stream:
        print(n, rate, len(old), file=stream)
        for step, cells in old.items():
            targets = proposals[step]
            print(step, len(targets), file=stream)
            for cell in cells:
                print(*cell, file=stream)
            for i, t in sorted(targets.items()):
                print(i, t["work"], t["low"], t["high"], file=stream)
    Path("node.out").unlink(missing_ok=True)
    name = "material::collision::node::one_step"
    result = subprocess.run(["./unit", "--exact", name, "--nocapture"], text=True,
                            capture_output=True, timeout=600)
    check(result.returncode == 0 and "test result: ok. 1 passed; 0 failed" in result.stdout
          and name in result.stdout, "Rust node "+result.stdout[-750:]+result.stderr[-750:])
    solutions = {}
    with Path("node.out").open() as stream:
        for step in old:
            label, k, status, *info = next(stream).split()
            check(label == "STEP" and int(k) == step, "Rust step order")
            if status != "solved":
                check(status in ("expansion", "bracket", "floor") and not info, "split rejection")
                solutions[step] = status
                continue
            iters, delta = info
            frame = Mesh([], [], [], [], [], [], int(iters), float(delta))
            for i in range(n+len(proposals[step])):
                label, j, *row = next(stream).split()
                check(label == "CELL" and int(j) == i, "Rust layer order")
                m, a, u, e, b, v, f, p, q, r = map(float, row)
                frame.old.append((a, u, e))
                frame.new.append((b, v, f))
                frame.mass.append(m)
                frame.pressure.append(p)
                frame.heat.append(q)
                frame.ratio.append(r)
            solutions[step] = frame
        check(next(stream, None) is None, "Rust output trailer")
    return solutions


def moments(cells, widths, masses):
    return [observed(h/m, e/m, q, cells[(i+1) % len(cells)][1])
            for i, ((_, q, e), h, m) in enumerate(zip(cells, widths, masses))]


def merge(states, cells, i, count):
    """Sum the conserved moments first. Compare kinetic variance with two independent modes."""
    left, right = cells[i][1], cells[(i+count) % len(cells)][1]
    outer = (right-left)**2/24
    inner = (cells[i+1][1]-(left+right)/2)**2/24 if count == 2 else 0.
    group = states[i:i+count]
    values = [fsum(s.moments()[j] for s in group)/count for j in range(6)]
    parent = State(values[1], values[3], values[2], outer+inner)
    error = max(abs(a-b) for a, b in zip(values, parent.moments()))
    check(error <= TOL, "two-piece kinetic decomposition")
    return parent, [(1/count, s) for s in group], outer, inner, error


def combined(old):
    h = balance.widths(old)
    states = moments(old, h, [1/len(old)]*len(old))
    return [(s, [(1., s)], s.k, 0., 0.) for s in states]


def check_mesh(old, mesh, proposals, dt):
    n, size = len(old), len(mesh.mass)
    a, b = balance.widths(mesh.old), balance.widths(mesh.new)
    left, right = moments(mesh.old, a, mesh.mass), moments(mesh.new, b, mesh.mass)
    v = [(x[1]+y[1])/2 for x, y in zip(mesh.old, mesh.new)]
    dq = [y[1]-x[1] for x, y in zip(mesh.old, mesh.new)]
    mass, p = mesh.mass, mesh.pressure
    # audit.strain uses a uniform mass 1/size. Undo only this factor.
    stresses = [s*m*size for s, m in zip(strain(v, a, b), mass)]
    force = [balance.pressure(c[2], h, k, m, dt, artificial=s)[0]
             for c, h, k, m, s in zip(mesh.old, a, b, mass, stresses)]
    faces = [traction(load, m, dt, -dq[i], -dq[(i+1) % size])
             for i, (load, m) in enumerate(zip(p, mass))]
    errors = {}

    def record(label, *terms):
        check(all(map(isfinite, terms)), label)
        errors[label] = max(errors.get(label, 0.), *(abs(x) for x in terms))

    for i, (m, x, y) in enumerate(zip(mass, left, right)):
        j = (i+1) % size
        l, r = faces[i]
        heat, dh = mesh.heat[i], b[i]-a[i]
        check(m > 0 and p[i] > 0 and heat >= 0 and (heat == 0. or dh < 0.), "load")
        secant, rev, _, _, _ = balance.pressure(m*x.e, a[i], b[i], m, dt, artificial=0.)
        scale = (b[i]/a[i])**(1-GAMMA)
        gain = 2*heat/((1+scale)*m*x.e)
        momentum = (mass[i-1]*(dq[i-1]+2*dq[i])+m*(2*dq[i]+dq[j]))/6
        record("drift", mesh.new[i][0]-mesh.old[i][0]-dt*v[i])
        record("inertia", momentum-dt*(p[i-1]-p[i]))
        record("traction", (faces[j][0]-r)*dt, (faces[j][0]-r)*dt*v[j])
        record("child_heat", (p[i]-secant)*(-dh)*(1+scale)/(2*scale)-heat)
        record("child_work", m*(y.e-x.e)+p[i]*dh,
               m*(y.e-x.e)-rev-2*scale*heat/(1+scale))
        record("ratio", y.entropy/x.entropy-1-gain, mesh.ratio[i]-scale)
        record("child_floor", min(0., y.e-x.e*scale), min(0., log(y.entropy/x.entropy)))
        record("child_momentum", m*(y.u-x.u)-dt*(l-r))
        record("child_energy", m*(y.moments()[5]-x.moments()[5])-dt*(l*v[i]-r*v[j]))
    return aggregate(old, mesh, proposals, dt, a, b, left, right, v, force, faces, errors, record)


def aggregate(old, mesh, proposals, dt, a, b, left, right, v, force, faces, errors, record):
    size, mass = len(left), 1/len(old)
    original, grouped = combined(old), []
    expected_entropy = 0.
    reflection = 0.
    i = 0
    for parent, (source, *_) in enumerate(original):
        request = proposals.get(parent)
        count = 2 if request is not None else 1
        j = i+count
        k = j % size
        before, _, _, old_inner, old_error = merge(left, mesh.old, i, count)
        merged = merge(right, mesh.new, i, count)
        after = merged[0]
        grouped.append(merged)
        record("kinetic", old_inner, old_error, merged[-1])
        record("initial", *(x-y for x, y in zip(source.moments(), before.moments())),
               mesh.old[i][0]-old[parent][0], mesh.old[i][1]-old[parent][1])
        record("mass", *(m-mass/count for m in mesh.mass[i:j]))
        l, r = faces[i][0], faces[j-1][1]
        record("parent_momentum", mass*(after.u-source.u)-dt*(l-r))
        record("parent_energy", mass*(after.moments()[5]-source.moments()[5])-dt*(l*v[i]-r*v[k]))
        record("parent_floor", min(0., after.e-source.e*(source.V/after.V)**(GAMMA-1)),
               min(0., log(after.entropy/source.entropy)))
        work = fsum(mesh.pressure[z]*(a[z]-b[z]) for z in range(i, j))
        record("parent_work", work-mass*(after.e-source.e))
        extra = 0.
        if request is not None:
            check(all(a[z] > b[z] and request["low"] <= mesh.pressure[z] <= request["high"]
                      for z in range(i, j)), "child compression and bracket")
            if request["work"]:
                record("requested", work-request["work"])
                current = fsum(force[z]*(a[z]-b[z]) for z in range(i, j))
                extra = (request["work"]-current)/fsum(a[z]-b[z] for z in range(i, j))
        record("force", *(mesh.pressure[z]-force[z]-extra for z in range(i, j)))
        for z in range(i, j):
            scale = (b[z]/a[z])**(1-GAMMA)
            expected_entropy += mesh.mass[z]*log1p(2*mesh.heat[z]/((1+scale)*mesh.old[z][2]))
            x, q, e = mesh.new[z]
            reflection = max(reflection, abs(q+mesh.new[-z][1]),
                             abs(x+mesh.new[-z][0]-(z != 0)), abs(e-mesh.new[-1-z][2]),
                             abs(mesh.mass[z]-mesh.mass[-1-z]), abs(b[z]-b[-1-z]),
                             abs(1/right[z].V-1/right[-1-z].V), abs(right[z].p-right[-1-z].p),
                             abs(right[z].entropy-right[-1-z].entropy))
        i = j
    check(i == size and reflection <= 1e-10, f"reflection or inventory {reflection}")
    before = balance.state(old)
    record("entropy", fsum(m*log(y.entropy/x.entropy) for m, x, y in zip(mesh.mass, left, right))
           -expected_entropy)
    record("energy", fsum(m*y.moments()[5] for m, y in zip(mesh.mass, right))-before["energy"])
    record("momentum", fsum(m*y.u for m, y in zip(mesh.mass, right))-before["momentum"])
    check(max(errors.values()) <= TOL and max(errors["child_work"], errors["parent_work"],
          errors.get("requested", 0.)) <= 1e-14, f"conservation {errors}")
    check(1 <= mesh.iterations <= 32 and 0 <= mesh.delta <= 5e-13, "Picard solve")
    errors.setdefault("requested", 0.)
    return grouped, dict(errors=errors, iterations=mesh.iterations, delta=mesh.delta,
                         reflection=reflection, min_pressure=min(s.p for s in right),
                         min_width=min(b), min_heat=min(s.e for s in right))
