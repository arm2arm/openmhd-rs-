"""Audit the coupled sheet with ordered gas faces and fixed, crossing particle labels."""
import math
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
if (HERE.parent/"material.py").is_file():
    sys.path.insert(0, str(HERE.parent))
import material as m
from material import check, require


CLOCKS = (192, 384)
ENDS = (98, 128, 192)


def boundary(state, start):
    """Check fields at the actual positions. Only gas occupies intervals."""
    gas, dm = state.gas, state.dm
    n = len(gas)
    require(n == len(dm) == len(start.gas) == len(start.dm), "species inventory")
    x, y = [u.x for u in gas], [p.x for p in dm]
    widths, gaps = m.widths(x), m.widths(y)
    mass, dust = [u.m for u in gas], [p.m for p in dm]
    require(all(math.isfinite(z) for z in x+y+gaps) and min(widths+mass+dust) > 0,
            "gas order, mass or particle position")
    require(mass == [u.m for u in start.gas] and dust == [p.m for p in start.dm], "changed mass")
    check((math.fsum(mass), math.fsum(dust)), (m.GAS, m.DM), "mass inventory")
    fg, fd = m.field(x, mass, y, dust)
    kinetic, internal, momentum, entropy, bound = [], [], [], [], []
    field_error = 0.
    for i, (u, p, h) in enumerate(zip(gas, dm, widths)):
        v = gas[(i+1) % n]
        require(min(u.h, u.rho, u.p, u.internal, u.entropy) > 0, "nonpositive gas")
        rho = u.m/h
        kinetic.append(u.m*((u.q+v.q)**2/8+(u.q-v.q)**2/24))
        internal.append(u.p*h/(m.GAMMA-1))
        momentum.append(u.m*(u.q+v.q)/2+p.m*p.q)
        entropy.append(u.p/(m.K0*rho**m.GAMMA))
        bound.append(m.K0*rho**m.GAMMA*h/(m.GAMMA-1))
        check((u.h, u.internal, u.kinetic), (h, internal[-1], kinetic[-1]), "gas integrals")
        check((u.rho, u.entropy/m.K0), (rho, entropy[-1]), "density and entropy", 1e-10)
        field_error = max(field_error, check(u[9:], fg[i], "gas field", 1e-10),
                          check(p[3:], fd[i], "particle field", 1e-10))
        other = gas[-1-i]
        # The reflected partner is fixed by the label even after a reversal.
        check((u.m/other.m, h/widths[-1-i], u.p/other.p, u.q+gas[-i].q,
               p.q+dm[-i].q, u.x+gas[-i].x, p.x+dm[-i].x),
              (1., 1., 1., 0., 0., float(i != 0), float(i != 0)), "reflection", 1e-10)
    binding = math.fsum(u.m*f[1]+p.m*g[0] for u, p, f, g in zip(gas, dm, fg, fd))/2
    force = math.fsum(f[2]+f[3]+d[1] for f, d in zip(fg, fd))
    reported = math.fsum(u.m*u.avg+p.m*p.phi for u, p in zip(gas, dm))/2
    net = math.fsum(u.left+u.right+p.force for u, p in zip(gas, dm))
    check((state.binding, state.force), (reported, net), "reported potential and force sums")
    totals = (binding, math.fsum(kinetic), math.fsum(p.m*p.q*p.q for p in dm)/2,
              math.fsum(internal), math.fsum(momentum), force)
    check(state[1:7], totals, "state totals", 1e-11)
    check(state[2:6], totals[1:5], "measured kinetic, thermal and momentum")
    require(max(map(abs, (*totals[-2:], state.momentum, state.force))) <= 1e-10, "net balance")
    ratio = totals[3]/math.fsum(bound)
    require(min(ratio, min(entropy)) >= 1-1e-10, "thermal or entropy floor")
    l, r = n//2-1, n//2
    span = widths[l]+widths[r]
    return dict(a=state.a, gas_mass=math.fsum(mass), dm_mass=math.fsum(dust),
                binding=binding, gas_ke=totals[1], dm_ke=totals[2], internal=totals[3],
                momentum=totals[4], net_force=force, max_field_error=field_error, thermal_ratio=ratio,
                min_k=min(entropy), max_k=max(entropy), central_k=(entropy[l]+entropy[r])/2,
                mean_log_k=math.fsum(u.m*math.log(k) for u, k in zip(gas, entropy))/m.GAS,
                central_width=span, central_density=(mass[l]+mass[r])/span,
                central_pressure=(gas[l].p*widths[l]+gas[r].p*widths[r])/span,
                min_pressure=min(u.p for u in gas), max_density=max(u.rho for u in gas),
                min_width=min(widths), dm_min_spacing=min(gaps), dm_min_i=gaps.index(min(gaps)))


def pressure(u, v, drift):
    """Distinguish time-centred dissipation H from heat above the closing adiabat."""
    require(min(u.h, v.h, u.m, u.internal, v.internal, drift) > 0, "stress domain")
    dh = v.h-u.h
    r = (v.h/u.h)**(1-m.GAMMA)
    q = 2*u.m/(u.h+v.h)*max(0., -dh/drift)**2
    heat = -q*dh
    scale = 2*r/(1+r)
    effective = m.pressure_star(u, v)+scale*q
    excess = scale*heat
    gain = 2*heat/((1+r)*u.internal)
    require(effective > 0 and min(heat, excess, gain) >= 0
            and all(map(math.isfinite, (effective, heat, excess, gain))), "invalid stress")
    return effective, heat, excess, gain


def layer(u, v, drift, *, terms=None):
    effective, heat, excess, gain = pressure(u, v, drift) if terms is None else terms
    work = math.fsum((v.internal, -u.internal, effective*(v.h-u.h)))
    dissipative = v.internal-u.internal*(v.h/u.h)**(1-m.GAMMA)-excess
    ratio = (v.p/u.p)*(v.h/u.h)**m.GAMMA
    error = abs((ratio-1)-gain)
    require(max(abs(work), abs(dissipative)) <= 1e-14, "local pressure work")
    require(ratio >= 1-1e-10 and error <= 1e-10, "entropy increment")
    return effective, heat, excess, ratio, error, abs(work)


def advance(old, new, left, right, step, loads, *, coupled=None):
    check((old.a, new.a), (step.a, step.b), "step endpoints")
    require(step.iterations.is_integer() and 1 <= step.iterations <= 32 and 0 <= step.dq <= 5e-13,
            "reported iteration bound")
    n = len(old.gas)
    d, k = step.drift, step.before+step.after
    check((k/d,), (math.sqrt(step.a*step.b),), "effective scale factor", 1e-10)
    # Use widths from the observed faces, independently of the reported h column.
    def cells(state):
        widths = m.widths([u.x for u in state.gas])
        return [u._replace(h=h) for u, h in zip(state.gas, widths)]
    before, after = cells(old), cells(new)
    if coupled is None:
        terms = [layer(u, v, d) for u, v in zip(before, after)]
    else:
        stresses = coupled(before, after, d)
        require(len(stresses) == n, "coupled pressure inventory")
        terms = [layer(u, v, d, terms=term) for u, v, term in zip(before, after, stresses)]
    stress, heat, excess, ratios, errors, work = zip(*terms)
    require(min(l.pressure for l in loads) > 0, "nonpositive pressure load")
    pressure_error = check([l.pressure for l in loads], stress, "pressure loads", 1e-10)
    fine, coarse = m.path(old, new, 8), m.path(old, new, 4)
    quad = check(fine, coarse, "path quadrature", 1e-11)
    force_error = check([f for load in loads for f in load[1:]], fine, "gravity loads", 1e-11)
    dq = [v.q-u.q for u, v in zip(old.gas, new.gas)]
    drifts, impulses, works, pressure_work = [], [], [], []
    for i, (u, v, p, q) in enumerate(zip(old.gas, new.gas, old.dm, new.dm)):
        # No wrapping or reordering. The point at index i follows its own path.
        dx, dy = v.x-u.x, q.x-p.x
        drifts.extend((dx-d*(u.q+v.q)/2, dy-d*(p.q+q.q)/2))
        inertia = (old.gas[i-1].m*(dq[i-1]+2*dq[i])+u.m*(2*dq[i]+dq[(i+1) % n]))/6
        gravity = fine[3*i]+fine[3*(i-1)+1]
        particle = fine[3*i+2]
        load = stress[i-1]-stress[i]
        impulses.extend((inertia-k*gravity-d*load, p.m*(q.q-p.q)-k*particle))
        works.extend((gravity*dx, particle*dy))
        pressure_work.append(load*dx)
    change = right["binding"]-left["binding"]
    kinetic = math.fsum(right[j]-left[j] for j in ("gas_ke", "dm_ke"))
    internal = right["internal"]-left["internal"]
    gravity_work = math.fsum(works)
    chain = change+gravity_work
    mech = kinetic+internal+k/d*change
    expansion = kinetic+internal+(old.a+new.a)/2*change
    expected = ((old.a+new.a)/2-k/d)*change
    check((expansion, step.expansion), (expected, expected), "expansion work", 1e-11)
    position, impulse = max(map(abs, drifts)), max(map(abs, impulses))
    require(0 <= step.quadrature <= 1e-11 and 0 <= step.position <= 1e-11
            and 0 <= step.impulse <= 1e-11 and max(position, impulse) <= 1e-11, "update bounds")
    stress_work = math.fsum(pressure_work)
    require(abs(internal+stress_work) <= 1e-11, "pressure work closure")
    require(max(map(abs, (chain, mech, step.chain, step.mech))) <= 1e-11, "mechanical identity")
    check(step[7:], (quad, position, impulse, chain, mech, expansion), "step diagnostics", 1e-11)
    return dict(iterations=int(step.iterations), reported_last_dq=step.dq,
                quadrature_max=quad, reported_quadrature_max=step.quadrature, max_load_error=force_error,
                max_pressure_error=pressure_error, drift_max=position, impulse_max=impulse,
                internal_work_max=max(work), min_ratio=min(ratios), max_ratio_error=max(errors),
                heat=math.fsum(heat), excess_internal=math.fsum(excess),
                pressure_work=stress_work, pressure_residual=internal+stress_work,
                gravity_work=k/d*gravity_work, binding_change=change, kinetic_change=kinetic,
                internal_change=internal, work_chain=chain, mech_residual=mech,
                expansion_residual=expansion, expansion_prediction=expected,
                expansion_mismatch=expansion-expected)


def support(gas):
    """Restrict the endpoint to the original 16 material intervals."""
    n = len(gas)
    require(n in m.SIDES, "profile grid")
    stride = n//16
    mass, width = [], []
    for i in range(0, n, stride):
        cells = gas[i:i+stride]
        j = (i+stride) % n
        h = gas[j].x+(j == 0)-gas[i].x
        amount = math.fsum(u.m for u in cells)
        require(h > 0 and amount > 0, "nonpositive restriction")
        check((h,), (math.fsum(u.h for u in cells),), "restricted width")
        width.append(h)
        mass.append(amount)
    check((math.fsum(mass), math.fsum(width)), (m.GAS, 1.), "restricted totals")
    return dict(mass=mass, width=width, density=[x/w for x, w in zip(mass, width)])


def summarize(n, clock, end, rows, steps, last):
    extrema = {}
    for choose, fields in ((min, ("min_k", "min_pressure", "min_width", "dm_min_spacing", "thermal_ratio")),
                           (max, ("max_k", "max_density", "central_density", "central_pressure"))):
        for field in fields:
            j = choose(range(len(rows)), key=lambda i: rows[i][field])
            extrema[field] = dict(step=j, value=rows[j][field])
    j = min(range(len(steps)), key=lambda i: steps[i]["min_ratio"])
    extrema["min_ratio"] = dict(step=j+1, value=steps[j]["min_ratio"])
    first = next((dict(step=j, a=row["a"], i=row["dm_min_i"], value=row["dm_min_spacing"])
                  for j, row in enumerate(rows) if row["dm_min_spacing"] <= 0), None)
    checks = {k: max(abs(s[k]) for s in rows) for k in ("momentum", "net_force", "max_field_error")}
    for k in ("iterations", "reported_last_dq", "quadrature_max", "reported_quadrature_max",
              "max_load_error", "max_pressure_error", "drift_max", "impulse_max", "internal_work_max",
              "max_ratio_error", "pressure_residual", "work_chain", "mech_residual",
              "expansion_residual", "expansion_mismatch"):
        checks[k] = max(abs(s[k]) for s in steps)
    totals = {k: math.fsum(s[k] for s in steps) for k in (
        "binding_change", "kinetic_change", "internal_change", "gravity_work", "pressure_work",
        "heat", "excess_internal", "pressure_residual", "work_chain", "mech_residual",
        "expansion_residual", "expansion_prediction", "expansion_mismatch")}
    return dict(n=n, clock=clock, end=end, steps=len(steps), boundaries=len(rows), initial=rows[0],
                final=rows[-1], extrema=extrema, max_abs=checks, signed_totals=totals,
                step_heat=[s["heat"] for s in steps], step_excess_internal=[s["excess_internal"] for s in steps],
                first_nonpositive_dm=first, support16=support(last.gas), passed=True)


def read(text, n, clock, end):
    require(n in m.SIDES and clock in CLOCKS and end in ENDS, "unsupported stream case")
    if isinstance(text, bytes):
        text = text.decode("ascii")
    stream = m.Reader(text)
    count = end*clock//192
    check(stream.row(f"STREAM_V1 {n} {clock} {count}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [stream.row(f"INITIAL {i}", 6) for i in range(n)]
    start = stream.state(0, n)
    check((start.a,), (m.A0,), "initial epoch")
    m.initial(labels, start)
    states, rows, steps = [start], [boundary(start, start)], []
    for j in range(1, count+1):
        info = m.Step(*stream.row(f"STEP {j}", 13))
        check(info[:5], m.factors(j, clock), "Einstein-de Sitter integrals")
        loads = [m.Load(*stream.row(f"LOAD {i}", 4)) for i in range(n)]
        new = stream.state(j, n)
        try:
            rows.append(boundary(new, start))
            steps.append(advance(states[-1], new, rows[-2], rows[-1], info, loads))
        except ValueError as exc:
            raise ValueError(f"step {j}: {exc}") from exc
        states.append(new)
    stream.row(f"END {count}", 0)
    require(next(stream.lines, None) is None, "trailing stream rows")
    return summarize(n, clock, end, rows, steps, states[-1]), states
