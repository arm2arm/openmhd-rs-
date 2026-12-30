"""Independent C2 reduction on periodic, nonuniform plane meshes, in comoving units."""
import argparse
import cmath
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
import growth as g
from growth import j, require, vector, GAS, GUIDE, GAMMA, DM, BUDGET, START

PROFILES = {"linear": ("fixed-linear", "planes"), "compact": ("fixed-compact", "planes-compact"),
            "product": ("fixed-product", "planes-product"),
            "half": ("fixed-product-e32", "planes-product-e32")}
GRIDS = {name: "EXPANDING_"+name.replace("-", "_").upper()+"_V1"
         for pair in PROFILES.values() for name in pair}


def values(stream, name, i, count):
    row = next(stream, "").split()
    require(row[:2] == [name, str(i)] and len(row) == count+2, "record "+name)
    vals = list(map(float, row[2:]))
    require(all(map(math.isfinite, vals)), "nonfinite "+name)
    return vals


def planes(coords, n):
    """Return centroid, width and relative volume deviation from lifted Voronoi midplanes."""
    require(len(coords) == 3*n and all(0 <= x < 1 for x in coords), "generator range")
    axes = []
    for d in range(3):
        x = coords[d*n:(d+1)*n]
        gap = [(x[(i+1) % n]-u) % 1 for i, u in enumerate(x)]
        require(all(0 < h < .5 for h in gap) and abs(math.fsum(gap)-1) <= 1e-13, "plane order")
        axes.append([((u+(gap[i]-gap[i-1])/4) % 1, (gap[i]+gap[i-1])/2) for i, u in enumerate(x)])
    centers, widths = [], []
    for k in range(n**3):
        c, h = zip(*(ax[k//stride % n] for ax, stride in zip(axes, (1, n, n*n))))
        centers.append(c)
        widths.append(h)
    volumes = [math.prod(h) for h in widths]
    require(abs(math.fsum(volumes)-1) <= 1e-12, "volume closure")
    return centers, widths, max(abs(v*n**3-1) for v in volumes)


def divergences(field, widths, n):
    """Check all three peaks using area-weighted intercept fits and opposite face pairs."""
    require(len(field) == len(widths) == n**3, "divergence inventory")
    def adjacent(i):
        for stride in (1, n, n*n):
            k = i//stride % n
            yield tuple(i+((k+offset) % n-k)*stride for offset in (-1, 1))
    pairs = [list(adjacent(i)) for i in range(len(field))]
    peaks = dict.fromkeys(j.DIV, 0.)
    slopes = []
    for i, links in enumerate(pairs):
        trace, clipped = [], []
        for k, u in enumerate(field[i]):
            # Eliminate three slopes from the intercept equation for the six samples.
            rhs, lhs, moments, differences = [], [], [], [0.]
            for d, (l, r) in enumerate(links):
                x = -(widths[l][d]+widths[i][d])/2
                y = (widths[r][d]+widths[i][d])/2
                a, b = field[l][k]-u, field[r][k]-u
                s, ss, t = x+y, x*x+y*y, a*x+b*y
                differences.extend((a, b))
                moments.append((s, ss, t))
                rhs.append((a+b-s*t/ss)/widths[i][d])
                lhs.append((2-s*s/ss)/widths[i][d])
            intercept = math.fsum(rhs)/math.fsum(lhs)
            grad = [(t-s*intercept)/ss for s, ss, t in moments]
            trace.append(grad[k])
            peak = max(abs(a*h) for a, h in zip(grad, widths[i]))/2
            room = min(max(differences), -min(differences))
            clipped.append(grad[k]*widths[i][k]*(min(1., room/peak) if peak else 1.))
        peaks["div_ls"] = max(peaks["div_ls"], abs(math.fsum(trace))/n)
        slopes.append(clipped)
    for i, links in enumerate(pairs):
        flux, limited = [], []
        for d, (l, r) in enumerate(links):
            jump = (field[r][d]-field[l][d])/2
            correction = (2*slopes[i][d]-slopes[l][d]-slopes[r][d])/4
            flux.append(jump/widths[i][d])
            limited.append((jump+correction)/widths[i][d])
        peaks["div_face"] = max(peaks["div_face"], abs(math.fsum(flux))/n)
        peaks["div_limited"] = max(peaks["div_limited"], abs(math.fsum(limited))/n)
    return peaks


def mean_wave(weights, centers, widths):
    # Fourier integral for a constant density on each periodic rectangular cell.
    def terms():
        for q, x, h in zip(weights, centers, widths, strict=True):
            z = math.pi*h[0]
            yield 2*q*cmath.exp(1j*math.tau*x[0])*math.sin(z)/z
    vals = list(terms())
    return complex(math.fsum(x.real for x in vals), math.fsum(x.imag for x in vals))


def endpoint(audit, i, row, gas, dm, n, guide, modes, centers, widths):
    require(len(gas) == len(dm) == n**3 and all(c["m"] > 0 for c in gas+dm)
            and all(c["volume"] > 0 for c in gas), "endpoint inventory")
    for c, x, h in zip(gas, centers, widths, strict=True):
        audit.check(i, "volume", c["volume"]/math.prod(h)-1)
        audit.check(i, "centroid", max(abs(math.remainder(u-v, 1.)) for u, v in zip(vector(c), x)))
    audit.check(i, "dm_mass_per_id", max(abs(c["m"]*n**3/DM-1) for c in dm))
    rho = [c["m"]/c["volume"] for c in gas]
    field = [tuple(x/math.sqrt(row["a"]) for x in vector(c, "B")) for c in gas]
    pressure = [(GAMMA-1)*((c["E"]-.5*math.hypot(*vector(c, "j"))**2/c["m"])/c["volume"]
                           -.5*math.hypot(*vector(c, "B"))**2) for c in gas]
    require(min(pressure) > 0, "endpoint pressure")
    if i == 0:
        g.initial(audit, gas, dm, rho, pressure, field, n, guide)
    both = gas+dm
    total = .5*math.fsum(c["m"]*c["potential"] for c in both)
    recovered = dict(gas_mass=math.fsum(c["m"] for c in gas), dm_mass=math.fsum(c["m"] for c in dm),
                     gas_E=math.fsum(c["E"] for c in gas),
                     dm_T=.5*math.fsum(c["m"]*math.hypot(*vector(c, "q"))**2 for c in dm),
                     max_acc=max(math.hypot(*vector(c, "g")) for c in both),
                     max_speed=max([math.hypot(*vector(c, "j"))/c["m"] for c in gas]
                                   +[math.hypot(*vector(c, "q")) for c in dm]),
                     rho_min=min(rho), rho_max=max(rho), p_min=min(pressure), p_max=max(pressure),
                     b_error=max(math.dist(b, (0., guide, 0.)) for b in field),
                     pair_error=total-g.potential(row), **divergences(field, widths, n))
    audit.check(i, "half_mass_potential", recovered["pair_error"], BUDGET)
    for d, key in enumerate("xyz"):
        recovered["p"+key] = math.fsum(c["j"+key] for c in gas)+math.fsum(c["m"]*c["q"+key] for c in dm)
        recovered["f"+key] = math.fsum(c["m"]*c["g"+key] for c in both)
        recovered["b"+key] = math.fsum(c["volume"]*b[d] for c, b in zip(gas, field))
    for k, v in recovered.items():
        audit.check(i, "replay_"+k, v-row[k], BUDGET)
    for name in j.DIV:
        audit.check(i, "endpoint_"+name, recovered[name]/GUIDE)
    recalculated = g.coefficients(gas, dm, field, pressure, guide)
    for key in g.SERIES:
        audit.check(i, "fourier_"+key, max(abs(x-y) for x, y in zip(recalculated[key], modes[key])), BUDGET)
    m = mean_wave((c["m"]/recovered["gas_mass"] for c in gas), centers, widths)
    b = mean_wave((c["volume"]*(q[1]-guide) for c, q in zip(gas, field)), centers, widths)
    magnetic = .5*math.fsum(c["volume"]*math.hypot(*q)**2 for c, q in zip(gas, field))
    return m, b, magnetic


def history(raw, grid, name, n, steps):
    warm = name in ("warm-zero", "warm-guide")
    require(grid in GRIDS and ((warm and n in (8, 16) and steps in (32, 64)) or
            (name in j.SCALES and n == 8 and steps == 32)), "unregistered run")
    require(b"\r" not in raw and raw.endswith(b"\n"), "output framing")
    lines = raw.decode("ascii").splitlines()
    stream = iter(lines)
    header = next(stream, "").split()
    guide = j.SCALES[name.removeprefix("warm-")]
    require(len(header) == 6 and header[:5] == [GRIDS[grid], name, str(n), str(4*n), str(steps)]
            and float(header[5]) == guide, "header")
    moving = grid in {moving_grid for _, moving_grid in PROFILES.values()} and warm
    audit, clocks = j.Audit(), []
    rows, intervals, cumulative = [], [], {}
    reference, _ = g.reference(guide, steps)
    normal = [(i+.5)/n for i in range(n)]*3
    for i, target in enumerate(reference):
        if i:
            step = j.read(stream, "STEP", i)
            gcl, residual, deviation, speed = values(stream, "MOTION", i, 4)
            require(min(gcl, residual, deviation, speed) >= 0, "negative motion magnitude")
            audit.check(i, "gcl", gcl, 1e-12)
            audit.check(i, "solve", residual, 1e-9)
        row = j.read(stream, "ROW", i)
        g.boundary(audit, i, row, steps, guide)
        modes = g.read_modes(stream, i) if warm else None
        coords = values(stream, "PLANES", i, 3*n)
        centers, widths, observed = planes(coords, n)
        distance = max(abs(math.remainder(u-v, 1.)) for u, v in zip(coords, normal))
        if not i or not moving:
            audit.check(i, "stationary_sites", distance)
            audit.check(i, "uniform_volume", observed)
        if i:
            audit.check(i, "deformation", deviation-observed, BUDGET)
            # Each component has its own plane speed. A tensor product contains
            # the combination of all three component maxima.
            axis = [max(abs(math.remainder(coords[k]-prior[k], 1.)) for k in range(t*n, (t+1)*n))
                    for t in range(3)]
            audit.check(i, "site_drift", math.hypot(*axis)-speed*step["dt"], BUDGET)
            if not moving:
                audit.check(i, "stationary_speed", speed)
        prior = coords
        if not i:
            first, start = row, modes
        if warm:
            metrics = g.measure(modes, start, target, guide, row["a"])
            rows.append(dict(step=i, growth=metrics["growth"], modes=metrics["modes"],
                             displacement=distance, volume_change=observed))
        if i in (0, steps):
            require(next(stream, "").split() == ["CELLS", str(n**3)], "endpoint rows")
            gas = [j.read(stream, "GAS", v) for v in range(n**3)]
            dm = [j.read(stream, "DM", v) for v in range(n**3)]
            if warm:
                m, b, energy = endpoint(audit, i, row, gas, dm, n, guide, modes, centers, widths)
            else:
                energy = .5*math.fsum(c["volume"]*math.hypot(*vector(c, "B"))**2 for c in gas)/row["a"]
            if not i:
                integral = energy
                initial_masses = [c["m"] for c in gas]
                if warm:
                    m0, b0 = m, b
            else:
                audit.check(i, "end_integral", energy-step["B1"], BUDGET)
                if moving:
                    audit.check(i, "missing_motion", int(min(distance, observed) <= 1e-10), 0)
        if i:
            change = g.budget(audit, i, steps, previous, row, step, guide, integral, cumulative)
            integral = step["B1"]
            intervals.append(dict(step=i, gcl=gcl, residual=residual, speed=speed, **change))
            raw_change = ((row["gas_E"]+row["dm_T"]+row["a"]*g.potential(row))
                          -(first["gas_E"]+first["dm_T"]+START*g.potential(first))
                          -math.fsum(v["expansion"] for v in intervals)-row["W_B"])
            audit.check(i, "endpoint_balance", raw_change-math.fsum(v["defect"] for v in intervals), BUDGET)
        if i >= steps//2:
            g.restart(stream, i, clocks, audit)
        previous = row
    require(next(stream, "").split() == ["END", str(steps)] and next(stream, None) is None, "termination")
    require(len({x["original"] for x in clocks}) == len(clocks), "restart epoch identity")
    extra = {}
    if warm:
        for species in ("gas", "dm"):
            t = rows[-1]["growth"][species]
            g.below(audit, steps, species+"_growth", t["relative_error"], .02)
            g.below(audit, steps, species+"_phase", t["phase"] if t["phase"] is not None else math.pi, .02)
        extra["volume_growth"] = g.signed(m/m0)
        if guide:
            response = (b-b0)/(guide*m0)
            extra["volume_flux"] = g.signed(response)
            extra["volume_induction_residual"] = g.signed(response-(m/m0-1))
    else:
        # Apply the original homogeneous checks unchanged to the original record types.
        body = [s for s in lines[1:] if not s.startswith(("PLANES ", "MOTION "))]
        header[0] = "EXPANDING_GUIDE_V1"
        null = j.history(("\n".join([" ".join(header), *body])+"\n").encode(), name)
        audit.failed.extend(null["failed"])
        extra["physical_ratios"] = null["physical_ratios"]
    mass_change = math.fsum(abs(c["m"]-old) for c, old in zip(gas, initial_masses))
    totals = {k: math.fsum(t[k] for t in intervals) for k in
              ("face_mass", "face_error", "kick_error", "gas_work", "face_work", "defect", "magnetic_work")}
    audit.check(steps, "transport", max(0., mass_change-2*totals["face_mass"]-totals["face_error"]), BUDGET)
    for k in ("face_error", "kick_error"):
        g.below(audit, steps, "absolute_"+k, math.fsum(abs(t[k]) for t in intervals), j.LIMIT)
    return dict(passed=not audit.failed, failures=audit.failed, maxima=audit.peak, totals=totals,
                endpoint_defect=raw_change, absolute_defect=math.fsum(abs(t["defect"]) for t in intervals),
                rows=rows, checkpoints=clocks, max_cfl=max(t["cfl"] for t in intervals), **extra)


def inventory(through, profile="linear"):
    require(profile in PROFILES and through in ("null", "n8", "n16"), "profile or stage")
    result = {}
    for grid in PROFILES[profile]:
        for field in j.SCALES:
            result[grid+"-"+field] = (grid, field, 8, 32)
            for n in {"null": (), "n8": (8,), "n16": (8, 16)}[through]:
                for steps in (32, 64):
                    result[f"{grid}-warm-{field}-{n}-{steps}"] = (grid, "warm-"+field, n, steps)
    return result


def authenticate(path, key, job, binary, case):
    grid, name, n, steps = case
    flags = [str(n)] if name.startswith("warm-") else []
    require(job["args"] == ["./solver", "--"+grid, name, *flags, str(steps)] and
            job["cpu"] == job["threads"] == 1 and job["inputs"] == {"solver": binary} and
            job["memory"] == "2Gi" and job["resources"][-1] == "2147483648" and
            job["resources"][0] == "x86_64" and job["name"].endswith("-"+key+".1"),
            "solver, arguments, or resources "+key)
    raw = lzma.decompress((path/(key+".xz")).read_bytes())
    proof = job["receipt"].splitlines()
    require(sha256(raw).hexdigest() == job["output_sha256"] and
            proof[-2:] == ["status 0", job["output_sha256"]+"  progress"] and
            binary+"  solver" in proof and job["resources"] == proof[1:5] and
            all(j.DIGEST.fullmatch(job[k]) for k in ("command_sha256", "image_sha256")), "receipt "+key)
    return raw


def review(path):
    archive = json.loads((path/"provenance.json").read_bytes(), object_pairs_hook=j.unique)
    jobs = archive["runs"]
    profile = archive.get("profile", "linear")
    cases = inventory(archive["through"], profile)
    binary = archive["solver"]
    require(cases.keys() == jobs.keys() and j.DIGEST.fullmatch(binary)
            and len({job["name"] for job in jobs.values()}) == len(cases), "run inventory")
    data = {}
    for key, case in cases.items():
        raw = authenticate(path, key, jobs[key], binary, case)
        data[key] = history(raw, *case)
    comparisons = {}
    for grid in PROFILES[profile]:
        subset = {k.removeprefix(grid+"-"): v for k, v in data.items() if k.startswith(grid+"-")}
        for n in (8, 16):
            if f"warm-guide-{n}-32" in subset:
                comparisons[f"{grid}-{n}"] = g.comparisons(subset, n)
    return dict(passed=all(r["passed"] for r in [*data.values(), *comparisons.values()]),
                cases=data, comparisons=comparisons)


def summary(report):
    result = {}
    for key, item in report["cases"].items():
        compact = {k: v for k, v in item.items() if k not in ("rows", "checkpoints", "maxima")}
        compact["peaks"] = {k: p["error"] for k, p in item["maxima"].items() if k in
                            (*j.DIV, "gcl", "solve", "volume", "centroid", "net_force", "momentum",
                             "site_drift", "gas_mass", "dm_mass", "mean_Bc", "endpoint_balance")}
        compact["restart_pairs"] = len(item["checkpoints"])
        if item["rows"]:
            last = item["rows"][-1]
            compact.update({k: last[k] for k in ("growth", "displacement", "volume_change")})
        result[key] = compact
    return dict(report, cases=result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--full", action="store_true")
    args = parser.parse_args()
    report = review(args.rows)
    print(json.dumps(report if args.full else summary(report), indent=2, sort_keys=True, allow_nan=False))
    raise SystemExit(0 if report["passed"] else 1)
