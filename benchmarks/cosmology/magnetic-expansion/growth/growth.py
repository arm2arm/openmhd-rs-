#!/usr/bin/env python3
"""Replay magnetized warm waves against the continuum two-fluid reference."""
import argparse
import cmath
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
JOINT = HERE.parent/"joint"
if not (HERE/"joint.py").is_file():
    sys.path.insert(0, str(JOINT))
import joint as j
from joint import BUDGET, DM, END, GAMMA, GAS, GUIDE, PRESSURE, START, require, vector

AMPLITUDE = .001
SOUND = .12
K = math.tau
NULL_PIN = "2bbe09559d3c770e2dca24b7c8cf02ed70defa9487bfba0aa7f4cda058a37bae"
HYDRO = (1.1958265705419329, 1.2499461185739973)  # 7cb8b2f6f0/report.json, runs.warm.target


def epoch(i, steps):
    a = START*(END/START)**(i/steps)
    return a, 2*(1/math.sqrt(START)-1/math.sqrt(a))


def below(audit, i, name, value, limit):
    """Keep the original strict inequalities at the equality boundary."""
    audit.check(i, name, value, limit)
    if abs(value) == limit:
        audit.failed.append(dict(step=i, check=name, error=abs(value), limit=limit))


def rhs(y, state, guide, sound):
    """y=ln(a). Flux freezing starts with a uniform transverse Bc."""
    g, u, d, v = state
    gravity = 1.5*(.16*g+.84*d)
    pressure = (K*sound)**2*g/math.exp(y)
    magnetic = (K*guide)**2*(g-1)/GAS
    return u, gravity-.5*u-pressure-magnetic, v, gravity-.5*v


def integrate(guide, sound, count):
    h = math.log(END/START)/count
    state = (1., 1., 1., 1.)
    result = [state]
    for i in range(count):
        y = math.log(START)+h*i

        def stage(fraction, slope):
            return rhs(y+h*fraction, tuple(x+h*fraction*z for x, z in zip(state, slope)), guide, sound)

        first = rhs(y, state, guide, sound)
        mid1 = stage(.5, first)
        mid2 = stage(.5, mid1)
        last = stage(1., mid2)
        state = tuple(x+h*(u+2*v+2*w+r)/6 for x, u, v, w, r in zip(state, first, mid1, mid2, last))
        result.append(state)
    return result


def reference(guide, steps):
    """Compare every common node, including both density derivatives."""
    coarse, fine = [integrate(guide, SOUND, count) for count in (256, 512)]
    difference = max(abs(x-y) for a, b in zip(coarse, fine[::2]) for x, y in zip(a, b))
    cold = integrate(0., 0., 256)
    exact = max(abs(x-epoch(i, 256)[0]/START) for i, state in enumerate(cold) for x in state)
    require(max(exact, difference) <= 1e-11 and 512 % steps == 0, "linear integration")
    if not guide:
        require(max(abs(x-y) for x, y in zip(fine[-1][::2], HYDRO)) <= 1e-11, "warm reference")
    return fine[::512//steps], dict(halving_max=difference, cold_max=exact)


def site(i, n, gas):
    return tuple((i//stride % n+(.5 if gas else 0))/n for stride in (1, n, n*n))


def divergence(field, n):
    """Independent h div Bc on the periodic cubic mesh, h=1/n."""
    require(len(field) == n**3, "divergence inventory")
    if n == j.N:
        return j.divergences(field)
    # On a cubic stencil, the least-squares trace equals the arithmetic
    # face sum. Reconstruct the limited slopes of both neighbours as well.
    def around(i, stride, direction):
        ix = (i//stride) % n
        return i+stride*((ix+direction) % n-ix)

    adjacent = [[(around(i, s, -1), around(i, s, 1)) for s in (1, n, n*n)]
                for i in range(len(field))]
    slopes = []
    peak = dict.fromkeys(j.DIV, 0.)
    for i, pairs in enumerate(adjacent):
        diag, limited = [], []
        for k, point in enumerate(field[i]):
            grad = [(field[r][k]-field[l][k])/2 for l, r in pairs]
            scale = max(map(abs, grad))/2
            stencil = [point]+[field[v][k] for pair in pairs for v in pair]
            room = min(max(stencil)-point, point-min(stencil))
            diag.append(grad[k])
            limited.append(grad[k]*min(1., room/scale) if scale else 0.)
        slopes.append(limited)
        peak["div_ls"] = max(peak["div_ls"], abs(math.fsum(diag)))
    for i, pairs in enumerate(adjacent):
        arithmetic = []
        linear = []
        for k, (l, r) in enumerate(pairs):
            low = (field[i][k]+field[l][k])/2
            high = (field[i][k]+field[r][k])/2
            arithmetic.append(high-low)
            linear.append(high-low+(2*slopes[i][k]-slopes[l][k]-slopes[r][k])/4)
        peak["div_face"] = max(peak["div_face"], abs(math.fsum(arithmetic)))
        peak["div_limited"] = max(peak["div_limited"], abs(math.fsum(linear)))
    return peak


def initial(audit, gas, dm, rho, pressure, field, n, guide):
    """Initial density and gas velocity carry the same cell-average sinc."""
    sinc = math.sin(math.pi/n)/(math.pi/n)
    errors = dict.fromkeys(("gas_q", "site", "dm_q", "rho", "pressure", "field", "potential"), 0.)
    for index, (cell, point) in enumerate(zip(gas, dm)):
        x, y, z = site(index, n, False)
        xc = (index % n+.5)/n
        shift = -AMPLITUDE*math.sin(K*x)/K
        q = -math.sqrt(START)*AMPLITUDE*sinc*math.sin(K*xc)/K
        factor = 1+AMPLITUDE*sinc*math.cos(K*xc)
        v = tuple(value/cell["m"] for value in vector(cell, "j"))
        err = dict(gas_q=math.dist(v, (q, 0., 0.)),
                   site=math.hypot(*(math.remainder(a-b, 1.) for a, b in
                                    zip(vector(point), (x+shift, y, z)))),
                   dm_q=math.dist(vector(point, "q"), (math.sqrt(START)*shift, 0., 0.)),
                   rho=abs(rho[index]/(GAS*factor)-1),
                   pressure=abs(pressure[index]/(PRESSURE*factor**GAMMA)-1),
                   field=math.dist(field[index], (0., guide, 0.))/GUIDE,
                   potential=max(abs(cell["phi"]), math.hypot(*vector(cell, "A"))))
        for key, value in err.items():
            errors[key] = max(errors[key], value)
    for key, value in errors.items():
        audit.check(0, "initial_"+key, value)


def endpoint(audit, i, row, gas, dm, n, guide, modes):
    count = n**3
    require(len(gas) == len(dm) == count and all(c["m"] > 0 for c in gas+dm)
            and all(c["volume"] > 0 for c in gas), "endpoint inventory")
    fixed = max(math.hypot(*(math.remainder(a-b, 1.) for a, b in zip(vector(c), site(k, n, True))))
                for k, c in enumerate(gas))
    audit.check(i, "fixed_gas_sites", fixed)
    audit.check(i, "cell_volume", max(abs(c["volume"]*count-1) for c in gas))
    audit.check(i, "particle_mass", max(abs(c["m"]*count/DM-1) for c in dm))
    rho = [c["m"]/c["volume"] for c in gas]
    field = [tuple(x/math.sqrt(row["a"]) for x in vector(c, "B")) for c in gas]
    pressure = [(GAMMA-1)*((c["E"]-.5*math.hypot(*vector(c, "j"))**2/c["m"])/c["volume"]
                           -.5*math.hypot(*vector(c, "B"))**2) for c in gas]
    audit.check(i, "positive_endpoint_pressure", int(min(pressure) <= 0), 0)
    if i == 0:
        initial(audit, gas, dm, rho, pressure, field, n, guide)
    both = gas+dm
    u = .5*math.fsum(c["m"]*c["potential"] for c in both)
    pair_error = u-row["mesh_pair"]-row["tree"]
    audit.check(i, "endpoint_pair", pair_error, BUDGET)
    recovered = dict(gas_mass=math.fsum(c["m"] for c in gas), dm_mass=math.fsum(c["m"] for c in dm),
                     gas_E=math.fsum(c["E"] for c in gas),
                     dm_T=.5*math.fsum(c["m"]*math.hypot(*vector(c, "q"))**2 for c in dm),
                     max_acc=max(math.hypot(*vector(c, "g")) for c in both),
                     max_speed=max([math.hypot(*vector(c, "j"))/c["m"] for c in gas]
                                   +[math.hypot(*vector(c, "q")) for c in dm]),
                     rho_min=min(rho), rho_max=max(rho), p_min=min(pressure), p_max=max(pressure),
                     b_error=max(math.dist(b, (0., guide, 0.)) for b in field),
                     pair_error=pair_error, **divergence(field, n))
    for d, key in enumerate("xyz"):
        recovered["p"+key] = math.fsum(c["j"+key] for c in gas)+math.fsum(c["m"]*c["q"+key] for c in dm)
        recovered["f"+key] = math.fsum(c["m"]*c["g"+key] for c in both)
        recovered["b"+key] = math.fsum(c["volume"]*b[d] for c, b in zip(gas, field))
    for key, value in recovered.items():
        audit.check(i, "replay_"+key, value-row[key], BUDGET)
    for key in j.DIV:
        audit.check(i, "cell_"+key, recovered[key]/GUIDE)
    recalculated = coefficients(gas, dm, field, pressure, guide)
    for key in SERIES:
        audit.check(i, "fourier_"+key,
                    max(abs(a-b) for a, b in zip(recalculated[key], modes[key])), BUDGET)
    return dict(recovered=recovered, half_mass_potential=u,
                magnetic_integral=.5*math.fsum(c["volume"]*math.hypot(*b)**2 for c, b in zip(gas, field)),
                max_A_star=max(math.hypot(*vector(c, "A")) for c in gas),
                max_abs_phi_star=max(abs(c["phi"]) for c in gas))


def boundary(audit, i, row, steps, guide):
    a, tau = epoch(i, steps)
    audit.check(i, "a", row["a"]-a, j.CLOCK)
    audit.check(i, "tau", row["tau"]-tau, j.CLOCK)
    require(row["a"] > 0 and row["rho_min"] <= row["rho_max"] and row["p_min"] <= row["p_max"]
            and all(row[k] >= 0 for k in ("max_speed", "max_acc", "b_error", "dm_T", *j.DIV)),
            f"invalid extrema at {i}")
    audit.check(i, "positive", int(min(row["rho_min"], row["p_min"]) <= 0), 0)
    for key, expected in (("gas_mass", GAS), ("dm_mass", DM)):
        audit.check(i, key, row[key]/expected-1)
    audit.check(i, "mean_Bc", math.dist(vector(row, "b"), (0., guide, 0.))/GUIDE)
    for key in j.DIV:
        audit.check(i, key, row[key]/GUIDE)
    if not guide:
        audit.check(i, "zero_Bc", row["b_error"]/GUIDE)
    audit.check(i, "momentum", math.hypot(*vector(row, "p")))
    audit.check(i, "net_force", math.hypot(*vector(row, "f")))
    audit.check(i, "pair_error", row["pair_error"], BUDGET)
    if i == 0:
        for key in ("W_G", "W_B"):
            audit.check(i, "initial_"+key, row[key], BUDGET)


def potential(row):
    return row["mesh_pair"]+row["tree"]


def budget(audit, i, steps, old, new, step, guide, previous_integral, cumulative):
    a, b = epoch(i-1, steps)[0], epoch(i, steps)[0]
    exact = j.factors(a, b)
    for key, value in exact.items():
        audit.check(i, key, step[key]-value, j.CLOCK)
    audit.check(i, "cfl", int(not 0 < step["cfl"] <= 1), 0)
    require(all(step[key] >= 0 for key in ("B0", "B1", "kick_error", "face_mass", "face_error",
                                           "pressure_error", "flux_error")), "negative diagnostic")
    audit.check(i, "source_pressure", step["pressure_error"])
    audit.check(i, "source_flux", step["flux_error"]/GUIDE)
    audit.check(i, "integral_continuity", step["B0"]-previous_integral, BUDGET)
    residual = {}
    for side, width in enumerate((exact["mid"]-a, b-exact["mid"])):
        integral = step[f"B{side}"]
        audit.check(i, f"source_integral_{side}", max(0., .5*guide**2-integral) if guide else integral,
                    BUDGET)
        expected = width*integral
        actual = step[f"WB{side}"]
        residual[f"source_work_{side}"] = actual-expected
        if guide:
            require(expected > 0, "missing magnetic integral")
            audit.check(i, f"relative_source_work_{side}", actual/expected-1)
    wb, wg = step["WB0"]+step["WB1"], step["gas_kick"]+step["dm_kick"]
    deg, dkd = new["gas_E"]-old["gas_E"], new["dm_T"]-old["dm_T"]
    du = potential(new)-potential(old)
    residual.update(kick_error=step["kick_error"], face_error=step["face_error"],
                    gas_closure=deg-wb-step["gas_kick"], dm_closure=dkd-step["dm_kick"],
                    energy_closure=deg+dkd-wb-wg, magnetic_ledger=new["W_B"]-old["W_B"]-wb,
                    gravity_ledger=new["W_G"]-old["W_G"]-wg)
    for key, value in residual.items():
        cumulative[key] = cumulative.get(key, 0.)+value
        audit.check(i, key, value, BUDGET)
        audit.check(i, "cumulative_"+key, cumulative[key], BUDGET)
    # This unresolved numerical defect includes live motion. Do not assign
    # the homogeneous-null threshold to it or add face work to the gas.
    return dict(defect=deg+dkd+(a+b)*du/2-wb, expansion=(b-a)*(potential(old)+potential(new))/2,
                gravity_work=wg, magnetic_work=wb, gas_work=step["gas_kick"], dm_work=step["dm_kick"],
                face_work=step["face_work"], mismatch=step["gas_kick"]-step["face_work"],
                face_mass=step["face_mass"], cfl=step["cfl"], **residual)


SERIES = ("gas", "dm", "qx", "by", "pressure")


def read_modes(stream, i):
    modes = {k: [] for k in SERIES}
    for r in (1, 2, 3):
        data = next(stream, "").split()
        require(data[:3] == ["MODE", str(i), str(r)] and len(data) == 3+2*len(SERIES), "mode inventory")
        values = list(map(float, data[3:]))
        require(all(map(math.isfinite, values)), "nonfinite mode")
        for key, x, y in zip(SERIES, values[::2], values[1::2]):
            modes[key].append(complex(x, y))
    return modes


def coefficients(gas, dm, field, pressure, guide):
    """The complex convention is cosine plus i times positive sine."""
    def measure(cells, values):
        return [complex(math.fsum(v*math.cos(r*K*u["x"]) for v, u in zip(values, cells)),
                        math.fsum(v*math.sin(r*K*u["x"]) for v, u in zip(values, cells)))
                for r in (1, 2, 3)]

    def density(cells):
        total = math.fsum(u["m"] for u in cells)
        return measure(cells, [2*u["m"]/total for u in cells])

    return dict(gas=density(gas), dm=density(dm),
                qx=measure(gas, [2*u["volume"]*u["jx"]/u["m"] for u in gas]),
                by=measure(gas, [2*u["volume"]*(b[1]-guide) for u, b in zip(gas, field)]),
                pressure=measure(gas, [2*u["volume"]*(p-PRESSURE) for u, p in zip(gas, pressure)]))


def signed(value):
    return dict(cos=value.real, sin=value.imag, amplitude=abs(value), phase=cmath.phase(value) if value else None)


def measure(modes, start, target, guide, a):
    """Keep the original initial amplitudes, phases and second/third harmonics."""
    g, u, d, v = target
    initial = start["gas"][0]
    require(abs(initial) > 0 and abs(start["dm"][0]) > 0, "missing initial fundamental")
    waves = {k: [signed(z) for z in col] for k, col in modes.items()}
    trends = {}
    for key, exact in (("gas", g), ("dm", d)):
        ratio = modes[key][0]/start[key][0]
        trends[key] = dict(**signed(ratio), target=exact, relative_error=abs(abs(ratio)/exact-1),
                           residual=signed(ratio-exact))
    # Continuity gives q_sin = -sqrt(a) D'_g δ_initial / k.
    # Pressure is adiabatic to linear order, in the unscaled stored P* units.
    p = modes["pressure"][0]/(GAMMA*PRESSURE*initial)
    q = 1j*K*modes["qx"][0]/(math.sqrt(a)*initial)
    trends.update(pressure=dict(**signed(p), target=g, residual=signed(p-g)),
                  qx=dict(**signed(q), target=u, residual=signed(q-u)), dm_derivative=v)
    if guide:
        b = (modes["by"][0]-start["by"][0])/(guide*initial)
        frozen = modes["gas"][0]/initial-1
        trends["by"] = dict(**signed(b), target=g-1, residual=signed(b-(g-1)),
                            measured_compression=signed(frozen), induction_residual=signed(b-frozen))
    return dict(modes=waves, growth=trends)


def restart(stream, i, checkpoints, audit):
    fields = next(stream, "").split()
    require(len(fields) == 4 and fields[:2] == ["RESTART", str(i)]
            and all(j.DIGEST.fullmatch(k) for k in fields[2:]), f"restart {i}")
    audit.check(i, "restart_mismatch", int(fields[2] != fields[3]), 0)
    checkpoints.append(dict(step=i, original=fields[2], restored=fields[3]))


def history(raw, name, n, steps):
    require(name in ("warm-zero", "warm-guide") and n in (8, 16) and steps in (32, 64),
            "unsupported warm case")
    require(b"\r" not in raw and raw.endswith(b"\n"), "expected LF records")
    stream = iter(raw.decode("ascii").splitlines())
    header = next(stream, "").split()
    guide = j.SCALES[name.removeprefix("warm-")]
    require(len(header) == 6 and header[:5] == ["EXPANDING_WARM_V1", name, str(n), str(4*n), str(steps)]
            and float(header[5]) == guide, "wrong case or guide")
    audit = j.Audit()
    trajectory, comparison = reference(guide, steps)
    intervals, rows, endpoints, cumulative, checkpoints = [], [], {}, {}, []
    raw_peak = 0.
    for i, target in enumerate(trajectory):
        if i:
            step = j.read(stream, "STEP", i)
        row = j.read(stream, "ROW", i)
        boundary(audit, i, row, steps, guide)
        modes = read_modes(stream, i)
        if i == 0:
            start, first = modes, row
        # A nonzero harmonic is bounded by twice the maximum departure
        # from a constant for all fixed, equal-volume gas cells.
        bounds = dict(gas=max(abs(row[k]/GAS-1) for k in ("rho_min", "rho_max")),
                      dm=1., qx=row["max_speed"], by=row["b_error"],
                      pressure=max(abs(row[k]-PRESSURE) for k in ("p_min", "p_max")))
        for key in SERIES:
            audit.check(i, "bound_"+key, max(0., max(map(abs, modes[key]))-2*bounds[key]), BUDGET)
        metrics = measure(modes, start, target, guide, row["a"])
        rows.append(dict(step=i, **row, **metrics))
        if i in (0, steps):
            require(next(stream, "").split() == ["CELLS", str(n**3)], "cell inventory")
            gas = [j.read(stream, "GAS", v) for v in range(n**3)]
            dm = [j.read(stream, "DM", v) for v in range(n**3)]
            endpoints[i] = endpoint(audit, i, row, gas, dm, n, guide, modes)
            if not i:
                integral = endpoints[i]["magnetic_integral"]
                first_mass = [c["m"] for c in gas]
            else:
                audit.check(i, "terminal_integral", step["B1"]-endpoints[i]["magnetic_integral"], BUDGET)
        if i:
            changes = budget(audit, i, steps, previous, row, step, guide, integral, cumulative)
            integral = step["B1"]
            halves = {k: step[k] for k in ("B0", "B1", "WB0", "WB1")}
            intervals.append(dict(step=i, source_halves=halves, **changes))
            raw_change = ((row["gas_E"]+row["dm_T"]+row["a"]*potential(row))
                          -(first["gas_E"]+first["dm_T"]+START*potential(first))
                          -math.fsum(t["expansion"] for t in intervals)-row["W_B"])
            audit.check(i, "end_to_end_energy", raw_change-math.fsum(t["defect"] for t in intervals), BUDGET)
            raw_peak = max(raw_peak, abs(raw_change))
        if i >= steps//2:
            restart(stream, i, checkpoints, audit)
        previous = row
    require(next(stream, "").split() == ["END", str(steps)] and next(stream, None) is None,
            "missing END or trailing data")
    require(len({x["original"] for x in checkpoints}) == len(checkpoints), "repeated epoch digest")
    for key in ("gas", "dm"):
        growth = rows[-1]["growth"][key]
        below(audit, steps, key+"_growth", growth["relative_error"], .02)
        below(audit, steps, key+"_phase", growth["phase"] if growth["phase"] is not None else math.pi, .02)
    totals = {k: math.fsum(v[k] for v in intervals) for k in intervals[0]
              if k not in ("step", "cfl", "source_halves")}
    absolute = {k: math.fsum(abs(v[k]) for v in intervals) for k in totals}
    mass_change = math.fsum(abs(c["m"]-old) for c, old in zip(gas, first_mass))
    audit.check(steps, "transport_bound", max(0., mass_change-2*totals["face_mass"]-totals["face_error"]),
                BUDGET)
    for key in ("face_error", "kick_error"):
        below(audit, steps, "sum_abs_"+key, absolute[key], j.LIMIT)
    return dict(passed=not audit.failed, failures=audit.failed, maxima=audit.peak,
                reference_checks=comparison, rows=rows, endpoints=endpoints, intervals=intervals,
                checkpoints=checkpoints, cumulative=totals, absolute_sums=absolute,
                raw_energy_peak=raw_peak, raw_energy_fraction=raw_peak/first["gas_E"],
                raw_energy_end=raw_change, gas_mass_change_l1=mass_change, max_cfl=max(v["cfl"] for v in intervals))


def inventory(through):
    sizes = {"null": (), "8": (8,), "16": (8, 16)}[through]
    cases = {name: (name, 8, 32) for name in j.SCALES}
    for size in sizes:
        for name in ("warm-zero", "warm-guide"):
            for count in (32, 64):
                cases[f"{name}-{size}-{count}"] = (name, size, count)
    return cases


def receipt(directory, key, job, binary, case):
    name, n, steps = case
    if name in j.SCALES:
        return j.receipt(directory, name, job, binary)
    lfs = job["trailing_lfs_removed"]
    require(key == f"{name}-{n}-{steps}" and job["args"] == ["./solver", name, str(n), str(steps)]
            and job["inputs"] == {"solver": binary} and job["return_code"] == 0
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job.get("compression") is None and type(lfs) is int and lfs in (0, 1),
            "command or requested resources "+key)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "observed resources "+key)
    raw = (directory/(key+".txt")).read_bytes()
    require(sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw+b"\n"*lfs).hexdigest() == job["output_sha256"], "output hash "+key)
    return raw


def equal_null(before, after):
    """Compare every physical record. Each stream has its own verified restart pairs."""
    def physical(raw):
        return re.sub(rb"(?m)^(RESTART [0-9]+) [a-f0-9]{64} [a-f0-9]{64}$", rb"\1", raw)
    return physical(before) == physical(after)


def comparisons(cases, n):
    changes = {}
    for kind in ("warm-zero", "warm-guide"):
        a, b = [cases[f"{kind}-{n}-{steps}"]["rows"][-1] for steps in (32, 64)]
        ratios = {}
        for key in ("gas", "dm"):
            first, second = [row["modes"][key][0]["amplitude"] for row in (a, b)]
            ratios[key] = abs(first/second-1) if second else None
        changes[kind] = dict(relative_change=ratios,
                             passed=all(v is not None and v < .001 for v in ratios.values()))
    contrasts = {}
    for steps in (32, 64):
        zero, guide = [cases[f"warm-{field}-{n}-{steps}"]["rows"][-1]["growth"]
                       for field in ("zero", "guide")]
        contrasts[steps] = {key: dict(measured=guide[key]["amplitude"]-zero[key]["amplitude"],
                                       target=guide[key]["target"]-zero[key]["target"])
                            for key in ("gas", "dm")}
    return dict(clock=changes, guide_minus_zero=contrasts, passed=all(k["passed"] for k in changes.values()))


def review(directory, through):
    manifest = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=j.unique)
    binary, jobs = manifest["binaries"]["expanding-guide"], manifest["runs"]
    require(j.DIGEST.fullmatch(binary) and re.fullmatch("[a-f0-9]{40}", manifest["revision"])
            and manifest["profile"] == "release" and manifest["lto"] == "off"
            and manifest["codegen_units"] == 16, "build identity")
    expected = inventory(through)
    names = {key for key, job in jobs.items() if job["inputs"].get("solver") == binary
             or job["args"][:2] in (["./solver", c] for c in ("zero", "guide", "warm-zero", "warm-guide"))
             or key in j.SCALES or key.startswith(("warm-zero-", "warm-guide-"))}
    files = {f.stem for f in directory.glob("*.txt")
             if f.stem in j.SCALES or f.stem.startswith(("warm-zero-", "warm-guide-"))}
    require(expected.keys() <= names == files and names <= inventory("16").keys(), "case inventory")
    old = JOINT/"rows"
    require(sha256((old/"provenance.json").read_bytes()).hexdigest() == NULL_PIN, "changed null manifest")
    prior = j.review(old)
    require(prior["passed"], "original null failed")
    cases = {}
    for key, case in expected.items():
        name, n, steps = case
        job = jobs[key]
        body = receipt(directory, key, job, binary, case)
        if key in j.SCALES:
            report = j.history(body, name)
            raw = (old/(key+".txt")).read_bytes()
            report["prior_output"] = prior["cases"][name]["archived_sha256"]
            report["identical_physics"] = equal_null(raw, body)
            report["passed"] = report["passed"] and report["identical_physics"]
        else:
            report = history(body, name, n, steps)
        cases[key] = dict(report, archived_sha256=job["archived_sha256"],
                          output_sha256=job["output_sha256"], resources=job["resources"])
    require(len({c["archived_sha256"] for c in cases.values()}) == len(cases), "repeated output")
    cross = {n: comparisons(cases, n) for n in (8, 16) if f"warm-zero-{n}-32" in cases}
    passed = all(c["passed"] for c in cases.values()) and all(c["passed"] for c in cross.values())
    return dict(through=through, cases=cases, comparisons=cross, passed=passed, binary=binary,
                revision=manifest["revision"], prior_binary=prior["binary"], prior_manifest=NULL_PIN)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=("null", "8", "16"), required=True)
    args = parser.parse_args()
    try:
        report = review(args.rows, args.through)
        print(json.dumps(report, indent=2, allow_nan=False, sort_keys=True))
    except (OSError, ValueError, TypeError, ArithmeticError, KeyError, IndexError, AttributeError) as exc:
        parser.exit(2, f"invalid growth archive: {exc}\n")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
