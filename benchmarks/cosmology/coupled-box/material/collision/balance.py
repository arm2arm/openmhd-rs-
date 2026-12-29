"""Reconstruct the work of the periodic collision, independently of shock finding."""
import math
import re


GAMMA = 5/3
BASE = 3/5
FIELDS = ("iterations", "delta", "min_width", "min_pressure", "max_drift", "max_impulse",
          "max_work", "min_ratio", "max_ratio_error", "momentum", "kinetic", "internal",
          "heat", "entropy")
SNAPSHOT = ("min_width", "min_pressure", "momentum", "kinetic", "internal", "entropy")
PAIRED = ("max_drift", "max_impulse", "max_work", "min_ratio", "max_ratio_error", "heat")
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def records(text, n, rate, *, strain=False):
    """Enforce the complete sample and step inventory, including the final pair."""
    require(n in (64, 128, 256) and rate in (16, 32), "unregistered collision")
    if isinstance(text, bytes):
        text = text.decode("ascii")
    require(text.isascii() and all(x.isprintable() or x == "\n" for x in text), "ASCII lines")
    stream = iter(text.splitlines())
    steps = n*rate

    def numbers(tag, count, integer=False):
        line = next(stream, "")
        require(line.startswith(tag+" "), "expected "+tag)
        parts = line[len(tag)+1:].split(" ")
        require(len(parts) == count and all(NUMBER.fullmatch(t) for t in parts), "bad fields "+tag)
        row = list(map(float, parts))
        require(all(map(math.isfinite, row)), "nonfinite "+tag)
        if integer:
            require(parts[0].isdecimal() and len(parts[0]) <= 2, "iteration count")
            row[0] = int(parts[0])
        return row

    header = "STRAIN_COLLISION_V1" if strain else "COLLISION_V1"
    require(next(stream, "") == f"{header} {n} {rate} {steps}", "header")
    diagnostics, frames = {}, {}
    for j in range(steps+1):
        if j:
            row = numbers(f"STEP {j}", len(FIELDS), integer=True)
            diagnostics[j] = dict(zip(FIELDS, row))
        if j == 1 or j % (steps//32) == 0 or (j+1) % (steps//32) == 0:
            require(next(stream, "") == f"FRAME {j}", f"missing frame {j}")
            frames[j] = [tuple(numbers(f"CELL {i}", 3)) for i in range(n)]
    require(next(stream, "") == f"END {steps}" and next(stream, None) is None, "trailer")
    require(len(frames) == 66, "frame inventory")
    return diagnostics, frames


def initial(n):
    def velocity(i):
        if i in (0, n//2):
            return 0.
        return 9/8 if i < n//2 else -9/8
    return [(i/n, velocity(i), BASE/(n*(GAMMA-1))) for i in range(n)]


def widths(cells):
    x = [u[0] for u in cells]
    return [b-a for a, b in zip(x, x[1:]+[x[0]+1.])]


def state(cells):
    """Each layer carries the kinetic energy of its velocity mean and variance."""
    n = len(cells)
    require(n >= 4 and n % 2 == 0 and all(math.isfinite(x) for u in cells for x in u),
            "cell inventory")
    mass = 1/n
    h = widths(cells)
    require(min(h) > 0 and all(i > 0 for _, _, i in cells), "nonpositive width or heat")
    rho = [mass/v for v in h]
    pressure = [(GAMMA-1)*u[2]/v for u, v in zip(cells, h)]
    entropy = [p/r**GAMMA for p, r in zip(pressure, rho)]
    require(min(pressure+rho+entropy) > 0, "nonpositive thermodynamic state")
    mirror = 0.
    kinetic, momentum = [], []
    for i, (x, q, energy) in enumerate(cells):
        right = cells[(i+1) % n][1]
        mean = (q+right)/2
        momentum.append(mass*mean)
        kinetic.append(mass*(mean**2+(q-right)**2/12)/2)
        # Nodes reflect onto -i, but the interval starting at i maps to -1-i.
        # The seam and the central node must each carry zero velocity.
        mirror = max(mirror, abs(x+cells[-i][0]-(i != 0)), abs(q+cells[-i][1]),
                     abs(energy-cells[-1-i][2]),
                     *(abs(a[i]-a[-1-i]) for a in (h, rho, pressure, entropy)))
    require(mirror <= 1e-10, "reflection")
    heat = math.fsum(u[2] for u in cells)
    motion = math.fsum(kinetic)
    result = dict(kinetic=motion, internal=heat, energy=motion+heat,
                  momentum=math.fsum(momentum), entropy=mass*math.fsum(math.log(k/BASE) for k in entropy),
                  min_width=min(h), max_width=max(h), min_pressure=min(pressure),
                  max_pressure=max(pressure), min_density=min(rho), max_density=max(rho),
                  min_k=min(entropy), max_k=max(entropy), reflection=mirror)
    require(all(map(math.isfinite, result.values())), "nonfinite state")
    return result


def strain_pressures(h0, h1, mass, dt):
    """Reconstruct Q from positive jumps of strain against the two neighbours."""
    n = len(h0)
    require(n >= 3 and n == len(h1) and all(math.isfinite(x) and x > 0
            for x in (*h0, *h1, mass, dt)), "strain domain")
    midpoint = [(a+b)/2 for a, b in zip(h0, h1)]
    rates = [2*max(0., a-b)/(dt*(a+b)) for a, b in zip(h0, h1)]
    out = []
    for i, c in enumerate(rates):
        excess = max(0., c-rates[i-1], c-rates[(i+1) % n])
        q = mass*midpoint[i]*excess**2
        upper = mass*max(0., (h0[i]-h1[i])/dt)**2/midpoint[i]
        require(math.isfinite(q) and 0 <= q <= upper*(1+1e-14), "strain bound")
        out.append(q)
    return out


def pressure(i0, h0, h1, mass, dt, *, artificial=None):
    """Return P*, reversible ΔI, H, excess ΔI and predicted fractional ΔK."""
    require(min(i0, h0, h1, mass, dt) > 0, "pressure domain")
    dh = h1-h0
    z = math.expm1((1-GAMMA)*math.log1p(dh/h0))
    r = 1+z
    reversible = i0*z
    secant = -reversible/dh if dh else (GAMMA-1)*i0/h0
    if artificial is None:
        artificial = (2*mass/(h0+h1))*max(0., -dh/dt)**2
    require(math.isfinite(artificial) and artificial >= 0 and (dh < 0 or artificial == 0),
            "pressure outside compression")
    loss = -artificial*dh
    scale = 2*r/(1+r)
    return secant+scale*artificial, reversible, loss, scale*loss, 2*loss/((1+r)*i0)


def pair(old, new, dt, *, strain=False):
    """Use actual nodal drifts and the cyclic, non-diagonal inertia."""
    n = len(old)
    require(n == len(new) and dt > 0, "unmatched pair")
    mass = 1/n
    h0, h1 = widths(old), widths(new)
    stresses = strain_pressures(h0, h1, mass, dt) if strain else [None]*n
    dq = [b[1]-a[1] for a, b in zip(old, new)]
    drift, forces, work, ratios, errors = [], [], [], [], []
    heats, excess, predicted = [], [], []
    for (x, u, i0), (y, v, i1), a, b, stress in zip(old, new, h0, h1, stresses):
        p, reversible, heat, over, gain = pressure(i0, a, b, mass, dt, artificial=stress)
        forces.append(p)
        drift.append(abs((y-x)-dt*(u+v)/2))
        # The first form avoids subtracting two nearly equal positive energies
        # after rounding the reversible part. Also check the total P* work.
        work.append(abs(math.fsum((i1, -i0, -reversible, -over))))
        require(abs(math.fsum((i1, -i0, p*(b-a)))) <= 1e-14, "local pressure work")
        ratio = (i1/i0)*(b/a)**(GAMMA-1)
        ratios.append(ratio)
        errors.append(abs((ratio-1)-gain))
        heats.append(heat)
        excess.append(over)
        predicted.append(mass*math.log1p(gain))
    impulse = []
    for i in range(n):
        change = mass*(dq[i-1]+4*dq[i]+dq[(i+1) % n])/6
        impulse.append(abs(change-dt*(forces[i-1]-forces[i])))
    result = dict(max_drift=max(drift), max_impulse=max(impulse), max_work=max(work),
                  min_ratio=min(ratios), max_ratio_error=max(errors), heat=math.fsum(heats),
                  excess_internal=math.fsum(excess), predicted_entropy_change=math.fsum(predicted))
    require(all(map(math.isfinite, result.values())), "nonfinite pair")
    local_limits(result)
    return result


def local_limits(row):
    for k, tol in (("max_drift", 1e-11), ("max_impulse", 1e-11),
                   ("max_work", 1e-14), ("max_ratio_error", 1e-10)):
        require(0 <= row[k] <= tol, k)
    require(row["min_ratio"] >= 1-1e-10 and row["heat"] >= 0, "entropy or heat")


def limits(row, energy):
    require(all(math.isfinite(row[k]) for k in FIELDS), "nonfinite step")
    require(1 <= row["iterations"] <= 32 and 0 <= row["delta"] <= 5e-13, "Picard solve")
    require(min(row["min_width"], row["min_pressure"], row["internal"]) > 0
            and row["kinetic"] >= 0, "state bounds")
    local_limits(row)
    require(abs(row["momentum"]) <= 1e-11, "momentum")
    require(abs(row["kinetic"]+row["internal"]-energy) <= 1e-11, "energy drift")


def read(text, n, rate, *, strain=False):
    """Check all step summaries, all saved states and all 33 complete transitions."""
    data, frames = records(text, n, rate, strain=strain)
    for u, v in zip(frames[0], initial(n)):
        require(u[:2] == v[:2] and abs(u[2]-v[2]) <= 1e-14, "initial collision")
    snapshots = {j: state(cells) for j, cells in frames.items()}
    first, last = snapshots[0], snapshots[n*rate]
    require(abs(first["kinetic"]-(81/128-27/(16*n))) <= 1e-14, "initial kinetic")
    require(abs(first["internal"]-BASE/(GAMMA-1)) <= 1e-14, "initial heat")
    dt = 1/(8*n*rate)
    audit = {k: 0. for k in SNAPSHOT+PAIRED}

    def compare(j, values, fields):
        for k in fields:
            error = abs(data[j][k]-values[k])
            audit[k] = max(audit[k], error)
            # Roundoff in a sum over up to 256 layers or a cellwise diagnostic.
            tol = 1e-15 if k == "max_work" else 1e-13
            require(error <= tol, f"step {j} measured {k}")

    pairs = []
    previous_entropy = first["entropy"]
    for j, row in data.items():
        try:
            limits(row, first["energy"])
            # The layer masses sum to one. Even between saved states the
            # mass-weighted log increment cannot fall below the least log ratio.
            require(row["entropy"]-previous_entropy >= math.log(row["min_ratio"])-1e-10,
                    "entropy inventory")
            previous_entropy = row["entropy"]
            if j in frames:
                current = snapshots[j]
                require(abs(current["energy"]-first["energy"]) <= 1e-11
                        and abs(current["momentum"]) <= 1e-11, "frame balance")
                compare(j, current, SNAPSHOT)
                if j-1 in frames:
                    result = pair(frames[j-1], frames[j], dt, strain=strain)
                    compare(j, result, PAIRED)
                    change = current["entropy"]-snapshots[j-1]["entropy"]
                    result["entropy_error"] = abs(change-result["predicted_entropy_change"])
                    require(result["entropy_error"] <= 1e-10, "integrated entropy")
                    pairs.append(result)
        except ValueError as exc:
            raise ValueError(f"step {j}: {exc}") from exc
    require(len(pairs) == 33, "incomplete frame pairs")
    peak = {k: max(row[k] for row in data.values()) for k in
            ("iterations", "delta", "max_drift", "max_impulse", "max_work", "max_ratio_error")}
    peak["abs_momentum"] = max(abs(row["momentum"]) for row in data.values())
    peak["abs_energy_drift"] = max(abs(row["kinetic"]+row["internal"]-first["energy"])
                                   for row in data.values())
    peak["reflection"] = max(s["reflection"] for s in snapshots.values())
    minimum = {k: min(row[k] for row in data.values()) for k in ("min_width", "min_pressure", "min_ratio")}
    signed = {k+"_change": last[k]-first[k] for k in ("momentum", "kinetic", "internal", "energy", "entropy")}
    signed["cumulative_heat"] = math.fsum(row["heat"] for row in data.values())
    paired = {k: max(row[k] for row in pairs) for k in
              ("max_drift", "max_impulse", "max_work", "max_ratio_error", "entropy_error")}
    paired["min_ratio"] = min(row["min_ratio"] for row in pairs)
    for k in ("heat", "excess_internal", "predicted_entropy_change"):
        paired[k] = math.fsum(row[k] for row in pairs)
    summary = dict(n=n, rate=rate, steps=n*rate, dt=dt, frames=len(frames), pairs=len(pairs),
                   initial=first, final=last, signed=signed, peak=peak, minimum=minimum,
                   paired=paired, audit_error=audit, passed=True)
    return summary, frames
