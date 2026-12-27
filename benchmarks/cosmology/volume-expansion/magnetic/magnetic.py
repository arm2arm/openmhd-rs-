"""Independent replay of synchronized expansion sources on moving product cells."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

sys.path.append(str(Path(__file__).resolve().parent.parent))
import review as v
from review import near, require

GUIDE = math.sqrt(v.GAS)/4
FIELDS = {"zero": 0., "guide": GUIDE}
GROUPS = {"a": ("static", "uniform"), "b": ("static", "offset"),
          "c": ("expanding", "uniform"), "d": ("expanding", "offset")}
A, B, W = [tuple(prefix+k for k in v.XYZ) for prefix in ("a", "b", "w")]
DIV = ("div_ls", "div_face", "div_limited")
ADDED = {
    "CASE": v.COLUMNS["CASE"]+" field guide",
    "STATE": v.COLUMNS["STATE"]+" bx by bz eb div_ls div_face div_limited",
    "GAS": v.COLUMNS["GAS"]+" ax ay az phi bx by bz wx wy wz div_ls div_face div_limited",
    "SOURCE": "i side a b integral work pressure_error flux_error",
    "SRC": ("i side id px py pz e0 e1 p0 p1 ax0 ay0 az0 phi0 bx0 by0 bz0 "
            "ax1 ay1 az1 phi1 bx1 by1 bz1"),
    "STAGE": ("i side iterations fallback rhs residual gcl correction rho_min p_min bx by bz "
              "geometry raw screened"),
    "FACE": "i lo hi ix iy iz mass px py pz energy bx by bz",
    "STEP": v.COLUMNS["STEP"]+" magnetic",
    "END": v.COLUMNS["END"]+" magnetic",
}


def cases(through):
    require(through in GROUPS, "unregistered release")
    for group, (regime, seed) in GROUPS.items():
        for steps in ((2,) if seed == "uniform" else (2, 4)):
            for field in FIELDS:
                yield group, (regime, seed, field, steps)
        if through == group:
            return


def receipt(directory, group, case, run, binary):
    key = v.name(case)
    args = ["timeout", "900", "./solver", "magnetic", *map(str, case)]
    tag = "vmg27"+group
    require(run["args"] == args and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 1 and run["memory"] == "2Gi"
            and run["return_code"] == 0 and run.get("compression") is None
            and run["group"] == tag and re.fullmatch(rf"om26-{tag}-{key}\.[1-9][0-9]*", run["name"])
            and all(v.DIGEST.fullmatch(run[k]) for k in ("command_sha256", "image_sha256")),
            "invocation "+key)
    arch, cpu, _, memory = run["resources"]
    require((arch, cpu, memory) == ("x86_64", "1", "2147483648"), "resources "+key)
    raw = (directory/(key+".txt")).read_bytes()
    removed = run["trailing_lfs_removed"]
    require(type(removed) is int and removed in (0, 1)
            and sha256(raw).hexdigest() == run["archived_sha256"], "archive hash "+key)
    raw += b"\n"*removed
    require(sha256(raw).hexdigest() == run["output_sha256"] and raw.endswith(b"\n")
            and b"\r" not in raw, "stdout hash or framing "+key)
    return raw


class Records(v.Records):
    def take(self, tag, **expected):
        if tag not in ADDED:
            return super().take(tag, **expected)
        parts = next(self.lines, "").split()
        keys = ADDED[tag].split()
        require(len(parts) == len(keys)+1 and parts[0] == tag, "bad record "+tag)
        row = {}
        for k, token in zip(keys, parts[1:]):
            name, eq, value = token.partition("=")
            require(name == k and eq and value, tag+" column "+k)
            if k in v.INTEGER or k in ("iterations", "fallback"):
                require(re.fullmatch("-?[0-9]+", value), tag+" integer "+k)
                value = int(value)
            elif k not in v.TEXT and k != "field":
                value = float(value)
                require(math.isfinite(value), "nonfinite "+tag+" "+k)
            row[k] = value
        require(all(row[k] == x for k, x in expected.items()), tag+" identity")
        return row

    def state(self, case, i):
        regime, seed, field, steps = case
        s = self.take("STATE", i=i)
        require(v.DIGEST.fullmatch(s["sha"]), "checkpoint digest")
        tau, a = v.clock(regime, i, steps)
        near(s["tau"], tau, "time", 1e-14)
        near(s["a"], a, "scale factor", 1e-14)
        bodies = {key: [self.take(key.upper(), i=i, id=j) for j in range(v.N)] for key in v.SPECIES}
        return s, bodies, state(s, bodies, seed, FIELDS[field])

    def source(self, i, side):
        row = self.take("SOURCE", i=i, side=side)
        cells = [self.take("SRC", i=i, id=j, side=side) for j in range(v.N)]
        return row, cells


def neighbours(j):
    for stride in (1, 3, 9):
        x = j//stride % 3
        yield j+stride*(2 if x == 0 else -1), j+stride*(-2 if x == 2 else 1)


def widths(gas):
    # The faces are consecutive midplanes. Their separation is half
    # the distance between the flanking generators, including the wrap.
    return [[((gas[r][axis]-gas[l][axis]) % 1.)/2
             for (l, r), axis in zip(neighbours(j), v.XYZ)] for j in range(v.N)]


def divergences(gas):
    """Signed trace, arithmetic and limited face divergences for each owner."""
    h = widths(gas)
    trace, clipped = [], []
    for i, g in enumerate(gas):
        diagonal, slopes = [], []
        for k, name in enumerate(B):
            # Solve the area-weighted six-neighbour fit in physical
            # coordinates by eliminating each slope from the intercept row.
            numer, denom, pairs, samples = [], [], [], [0.]
            for d, (l, r) in enumerate(neighbours(i)):
                x, y = -(h[l][d]+h[i][d])/2, (h[r][d]+h[i][d])/2
                a, b = gas[l][name]-g[name], gas[r][name]-g[name]
                samples.extend((a, b))
                s, ss, t = x+y, x*x+y*y, x*a+y*b
                weight = g["volume"]/h[i][d]
                numer.append(weight*(a+b-s*t/ss))
                denom.append(weight*(2-s*s/ss))
                pairs.append((s, ss, t))
            intercept = math.fsum(numer)/math.fsum(denom)
            grad = [(t-s*intercept)/ss for s, ss, t in pairs]
            peak = max(abs(a*x)/2 for a, x in zip(grad, h[i]))
            room = min(max(samples), -min(samples))
            alpha = min(1., room/peak) if peak else 1.
            diagonal.append(grad[k])
            slopes.append(alpha*grad[k]*h[i][k])
        trace.append(math.fsum(diagonal))
        clipped.append(slopes)
    for i in range(v.N):
        mean, limited = [], []
        for d, (l, r) in enumerate(neighbours(i)):
            jump = (gas[r][B[d]]-gas[l][B[d]])/2
            extra = (2*clipped[i][d]-clipped[l][d]-clipped[r][d])/4
            mean.append(jump/h[i][d])
            limited.append((jump+extra)/h[i][d])
        yield trace[i], math.fsum(mean), math.fsum(limited)


def magnetic_energy(volume, field):
    return volume*v.dot(field, field)/2


def state(s, bodies, seed, guide):
    gas = bodies["gas"]
    root = math.sqrt(s["a"])
    target = (0., guide, 0.)
    bc = [v.scalar(1/root, v.vector(g, B)) for g in gas]
    eb = [magnetic_energy(g["volume"], v.vector(g, B)) for g in gas]
    total = math.fsum(eb)
    near(s["eb"], total, "magnetic energy")
    # Pass only material energy to the original gas pressure and IC checks.
    material = [dict(g, energy=g["energy"]-e) for g, e in zip(gas, eb)]
    data = v.check_state(dict(s, eg=s["eg"]-total), dict(bodies, gas=material), seed)
    data["eg"] = math.fsum(g["energy"] for g in gas)
    near(s["eg"], data["eg"], "gas total energy")
    mean = v.sum_vectors([v.scalar(g["volume"], b) for g, b in zip(gas, bc)])
    near(math.dist(mean, target), 0., "comoving mean flux", v.BUDGET*GUIDE)
    near(math.dist(mean, v.vector(s, B)), 0., "reported mean flux")
    error = max(math.dist(b, target) for b in bc)/GUIDE
    if not s["i"] or seed == "uniform":
        require(error <= v.BUDGET, "initial or uniform guide")
    if not s["i"]:
        require(all(g[k] == 0 for g in gas for k in (*A, "phi", *W)), "initial A, phi or velocity")
    if not guide:
        require(all(g[k] == 0 for g in gas for k in (*A, "phi", *B)), "zero magnetic state")
    peaks = dict.fromkeys(DIV, 0.)
    for g, values in zip(gas, divergences(gas)):
        for k, value in zip(DIV, values):
            near(g[k], value, "cell "+k)
            peaks[k] = max(peaks[k], abs(value)*g["volume"]**(1/3)/root)
    for k in DIV:
        near(s[k], peaks[k], "peak "+k)
    s.update(bc_max_departure_over_guide=error, max_p=max(g["pressure"] for g in gas),
             max_rho=max(g["mass"]/g["volume"] for g in gas),
             max_a_star=max(v.norm(v.vector(g, A)) for g in gas),
             max_phi_star=max(abs(g["phi"]) for g in gas))
    return data


def source(row, cells, gas, field, a, b, kick):
    """Match the opening pre-source or closing post-source to its kicked boundary."""
    near(row["a"], a, "source start", 1e-14)
    near(row["b"], b, "source end", 1e-14)
    require(len(cells) == len(gas) == len(field) == v.N, "source inventory")
    # Use the actual, verified factors in the small difference b-a.
    a, b = row["a"], row["b"]
    ratio = math.sqrt(b/a)
    opening = row["side"] == "open"
    suffix, sign = ("0", 1) if opening else ("1", -1)
    pressure_error = flux_error = 0.
    eb0, eb1, changes = [], [], []
    for c, g, f in zip(cells, gas, field):
        mass, vol = g["mass"], g["volume"]
        expected = tuple(g[k]+sign*mass*kick*f[x] for k, x in zip(v.P, v.XYZ))
        p = v.vector(c, v.P)
        near(math.dist(p, expected), 0., "kick momentum")
        kinetic = v.dot(p, p)/(2*mass)
        old = v.vector(g, v.P)
        near(c["e"+suffix]-g["energy"], kinetic-v.dot(old, old)/(2*mass), "kick energy")
        for key in (*A, "phi", *B):
            near(c[key+suffix], g[key], "source boundary "+key)
            near(c[key+"1"], c[key+"0"]*(ratio**3 if key == "phi" else ratio), "scale "+key)
        for tag, energies in (("0", eb0), ("1", eb1)):
            mag = magnetic_energy(vol, tuple(c[k+tag] for k in B))
            energies.append(mag)
            pressure = (v.GAMMA-1)*(c["e"+tag]-kinetic-mag)/vol
            require(pressure > 0 and c["p"+tag] > 0, "nonpositive source pressure")
            near(pressure/c["p"+tag], 1., "source EOS", v.BUDGET)
            near(c["p"+tag]/g["pressure"], 1., "source boundary pressure", v.BUDGET)
        changes.append(c["e1"]-c["e0"])
        near(changes[-1], eb1[-1]-eb0[-1], "source material energy")
        flux_error = max(flux_error, *(abs(c[k+"1"]/math.sqrt(b)-c[k+"0"]/math.sqrt(a)) for k in B))
        pressure_error = max(pressure_error, abs(c["p1"]/c["p0"]-1))
    integral = math.fsum(eb0)/a
    work = (b-a)*integral
    near(row["integral"], integral, "source integral")
    near(row["work"], work, "magnetic work")
    if work:
        near(row["work"]/work, 1., "relative magnetic work", v.BUDGET)
    else:
        require(row["work"] == 0., "work without field or scale change")
    near(math.fsum(changes), work, "measured source work")
    near(row["pressure_error"], pressure_error, "source pressure error")
    near(row["flux_error"], flux_error, "source flux error")
    require(0 <= row["pressure_error"] <= v.BUDGET and pressure_error <= v.BUDGET
            and 0 <= row["flux_error"] <= v.BUDGET*GUIDE and flux_error <= v.BUDGET*GUIDE,
            "source pressure or flux drift")
    return dict(row, eb0=math.fsum(eb0), eb1=math.fsum(eb1), reconstructed_work=work,
                material_residual=math.fsum(changes)-work)


def sweeps(rows, old, new):
    """Exact geometric volumes for the linear product-plane paths, not native fluxes."""
    h0, h1 = widths(old), widths(new)
    axes = {key: k % 3 for k, key in enumerate(v.face_keys())}
    for face in rows:
        key = v.vector(face, ("lo", "hi", "ix", "iy", "iz"))
        require(key in axes, "duplicate, missing or misoriented face")
        d = axes.pop(key)
        i, j = key[:2]
        x = v.XYZ[d]
        sign = -1 if key[2+d] else 1
        travel = sign * math.fsum(math.remainder(new[t][x]-old[t][x], 1.) for t in (i, j))/2
        a, b = (k for k in range(3) if k != d)
        # Integrate the product of two linearly changing side lengths.
        area = ((h0[i][a]*h0[i][b] + h1[i][a]*h1[i][b])/3
                + (h0[i][a]*h1[i][b] + h1[i][a]*h0[i][b])/6)
        face["volume"] = area*travel
    require(not axes, "incomplete face coverage")


def flux(rows, old, new, opened, closed):
    """Reconstruct the five conserved changes across the drift alone."""
    sweeps(rows, old, new)
    changes = {k: [[] for _ in old] for k in ("mass", *v.P, "energy", *B)}
    for face in rows:
        for k, values in changes.items():
            values[face["lo"]].append(-face[k])
            values[face["hi"]].append(face[k])
    peak = {}
    for k in ("mass", *v.P, "energy"):
        errors = []
        for j, (o, c) in enumerate(zip(opened, closed)):
            if k == "mass":
                delta = new[j][k]-old[j][k]
            else:
                delta = c["e0"]-o["e1"] if k == "energy" else c[k]-o[k]
            errors.append(abs(delta-math.fsum(changes[k][j])))
        peak[k] = max(errors)
        near(peak[k], 0., "drift incidence "+k)
    # The induction flux updates the target. The screened curl may differ.
    target_errors = []
    for j, (o, c) in enumerate(zip(opened, closed)):
        target = [(old[j]["volume"]*o[k+"1"]+math.fsum(changes[k][j]))/new[j]["volume"] for k in B]
        target_errors.append(math.dist(target, [c[k+"0"] for k in B]))
    return dict(max_abs=peak, target_to_curl_max=max(target_errors))


def stages(rows, middle, guide, step, sources):
    for row in rows:
        require(row["iterations"] >= 0 and 0 <= row["fallback"] <= 3*v.N
                and row["rhs"] >= 0 and 0 <= row["residual"] <= 1e-9
                and 0 <= row["gcl"] <= 1e-12 and row["correction"] >= 0
                and min(row["rho_min"], row["p_min"]) > 0, "stage diagnostics")
        near(math.dist(v.vector(row, B), (0., math.sqrt(middle)*guide, 0.)), 0., "stage mean field")
    near(step["gcl"], max(row["gcl"] for row in rows), "step GCL", 1e-14)
    change = sources[1]["eb0"] - sources[0]["eb1"]
    delta = math.fsum(rows[1][k] for k in ("geometry", "raw", "screened"))
    near(change, delta, "corrector magnetic transfer")
    return dict(predictor=rows[0], corrector=rows[1], drift_magnetic_change=change,
                transfer_residual=change-delta)


def interval(case, before, after, forces, pair, stage, faces, row):
    regime, seed, field, steps = case
    (start, old, x), (end, new, y) = before, after
    (origin, opened), (target, closed) = forces
    for (f, values), bodies in zip(forces, (old, new)):
        v.check_force(f, values, bodies, seed)
    k0, drift, k1 = v.factors(regime, row["i"], steps)
    a, b = start["a"], end["a"]
    m = math.sqrt(a*b)
    left, right = pair
    sources = [source(*left, old["gas"], opened["gas"], a, m, k0),
               source(*right, new["gas"], closed["gas"], m, b, k1)]
    wb = math.fsum(r["reconstructed_work"] for r in sources)
    near(row["magnetic"], wb, "sum of source works")
    diag = stages(stage, m, FIELDS[field], row, sources)
    incidence = flux(faces, old["gas"], new["gas"], left[1], right[1])
    for g, h in zip(old["gas"], new["gas"]):
        for coord, velocity in zip(v.XYZ, W):
            near(h[velocity], math.remainder(h[coord]-g[coord], 1.)/drift, "generator velocity")
    # The previous mechanical checks expect the gas change less any other source.
    mechanical = dict(end, eg=end["eg"]-wb)
    result = v.check_step(row, (start, mechanical), (old, new), origin, target,
                          opened, closed, faces, (regime, seed, 30, steps))
    deg, dkd = y["eg"]-x["eg"], y["kd"]-x["kd"]
    defect = deg + dkd + (a+b)*(target["u"]-origin["u"])/2 - wb
    near(row["defect"], defect, "replayed raw defect")
    near(deg-wb, row["gas_work"], "replayed gas energy", v.BUDGET)
    near(dkd, row["dm_work"], "replayed particle energy", v.BUDGET)
    return dict(result, gas_energy_change=deg, dm_kinetic_change=dkd,
                replay_defect=defect, gas_less_source=deg-wb, sources=sources,
                stage=diag, incidence=incidence)


def matched_force(previous, current):
    (f, old), (g, new) = previous, current
    for k in f.keys()-{"i", "side"}:
        near(g[k], f[k], "continuous "+k, v.FORCE_TOL)
    for species in v.SPECIES:
        for x, y in zip(old[species], new[species]):
            for k in (*v.XYZ, "phi"):
                near(x[k], y[k], "continuous "+species+" field", v.FORCE_TOL)


def read(raw, case):
    regime, seed, field, steps = case
    special = seed == "offset" and steps == 4
    r = Records(raw)
    header = r.take("CASE", version=2, regime=regime, seed=seed, pm=30, steps=steps,
                    restart=int(special), refine=0, field=field)
    near(header["guide"], FIELDS[field], "guide label", 1e-14)
    states, records, samples = [r.state(case, 0)], [], []
    for i in range(1, steps+1):
        forces = [(r.take("FORCE", i=i, side=k), r.field(i, k)) for k in ("open", "close")]
        if samples:
            matched_force(samples[-1], forces[0])
        else:
            samples.append(forces[0])
        samples.append(forces[1])
        sources = [r.source(i, k) for k in ("open", "close")]
        stage = [r.take("STAGE", i=i, side=k) for k in ("predictor", "corrector")]
        faces = [r.take("FACE", i=i) for _ in range(3*v.N)]
        row = r.take("STEP", i=i)
        states.append(r.state(case, i))
        records.append(interval(case, states[-2], states[-1], forces, sources, stage, faces, row))
    require(len({s["sha"] for s, _, _ in states}) == steps+1, "repeated state digest")
    result = dict(header=header)
    if special:
        result["restart"] = r.take("RESTART", start=steps//2, rows=steps//2,
                                   middle=states[steps//2][0]["sha"], final=states[-1][0]["sha"])
    end = r.take("END", steps=steps)
    require(next(r.lines, None) is None, "trailing output")
    require(0 <= end["seconds"] <= 900 and 0 < end["rss_kib"] <= 2**21, "run resource limit")
    for k in (*v.TOTALS, "magnetic"):
        near(end[k], math.fsum(s[k] for s in records), "accumulated "+k)
    for k in ("work_error", "mass_error"):
        require(0 <= end[k] <= v.BUDGET and math.fsum(s[k] for s in records) <= v.BUDGET,
                "cumulative "+k)
        require(math.fsum(s["replay_"+k] for s in records) <= v.BUDGET, "replayed "+k)

    def energy(index):
        s, _, checked = states[index]
        return checked["eg"] + checked["kd"] + s["a"]*samples[index][0]["u"]

    change = energy(-1)-energy(0)
    expansion = math.fsum((states[i+1][0]["a"]-states[i][0]["a"]) *
                          (samples[i+1][0]["u"]+samples[i][0]["u"])/2 for i in range(steps))
    magnetic = math.fsum(z["reconstructed_work"] for s in records for z in s["sources"])
    defect = change-expansion-magnetic
    closure = defect-math.fsum(s["replay_defect"] for s in records)
    near(end["closure"], closure, "reported closure")
    near(end["defect"], defect, "accumulated raw defect")
    near(end["magnetic"], magnetic, "accumulated source work")
    near(change, end["defect"]+end["expansion"]+end["magnetic"], "endpoint ledger")
    require(max(abs(closure), abs(end["closure"])) <= v.ENERGY, "endpoint energy identity")
    if seed == "offset":
        force = v.norm(v.vector(samples[0][0], ("gx", "gy", "gz")))
        actual = v.aggregate(samples[0][1], states[0][1])
        shift = max(s["volume_change"] for _, _, s in states[1:])
        require(min(force, v.norm(v.vector(actual, ("gx", "gy", "gz"))), shift,
                    end["transported"]) > v.BUDGET, "inactive offset experiment")
        result["growth"] = v.growth(states[0][0], states[-1][0])
    else:
        expected = (states[-1][0]["a"]-states[0][0]["a"])*FIELDS[field]**2/2
        near(magnetic, expected, "uniform source work")
        if expected:
            near(magnetic/expected, 1., "relative uniform source work", v.BUDGET)
    result.update(states=[s for s, _, _ in states], forces=[f for f, _ in samples],
                  steps=records, totals=end, replay_closure=closure, energy_change=change,
                  replay_defect=defect, replay_magnetic=magnetic, replay_expansion=expansion,
                  signed_face_minus_kick=math.fsum(s["gas_work_delta"] for s in records),
                  absolute_face_minus_kick=math.fsum(abs(s["gas_work_delta"]) for s in records))
    return result, [(s, bodies, f, fields) for (s, bodies, _), (f, fields) in zip(states, samples)]


def compare(left, right):
    """Second minus first. All offset comparisons also retain the original force metrics."""
    (base, old), (trial, new) = left, right
    matched_force(old[0][2:], new[0][2:])
    stride, remainder = divmod(len(new)-1, len(old)-1)
    require(stride >= 1 and not remainder, "unmatched endpoint")
    rows = []
    for i, (state0, bodies0, _, _) in enumerate(old):
        state1, bodies1, _, _ = new[i*stride]
        for k in ("a", "tau"):
            near(state0[k], state1[k], "matched "+k, 1e-14)
        row = {k: state1[k]-state0[k] for k in (*B, *DIV, "eb", "eg", "p_min", "max_p", "entropy")}
        row["a"], row["tau"] = state0["a"], state0["tau"]
        row["material"] = row["eg"]-row["eb"]
        row["max_abs_pressure_change"] = max(abs(a["pressure"]-b["pressure"])
                                             for a, b in zip(bodies0["gas"], bodies1["gas"]))
        if i == 0:
            near(row["material"], 0., "matched initial material energy")
            near(row["max_abs_pressure_change"], 0., "matched initial pressure")
        rows.append(row)
    result = dict(states=rows, magnetic=trial["replay_magnetic"]-base["replay_magnetic"],
                  defect=trial["replay_defect"]-base["replay_defect"])
    if "growth" in base:
        result["volume"] = v.compare(left, right)
    return result


def review(directory, through):
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=v.unique)
    binary = meta["binaries"]["volume-expansion"]
    require(v.DIGEST.fullmatch(binary) and re.fullmatch("[a-f0-9]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "source or build identity")
    results, comparisons = {}, {}
    for group, case in cases(through):
        key = v.name(case)
        run = meta["runs"][key]
        raw = receipt(directory, group, case, run, binary)
        results[case] = read(raw, case)
        results[case][0].update(output_sha256=run["output_sha256"],
                                archived_sha256=run["archived_sha256"], workflow=run["name"])
        regime, seed, field, steps = case
        if field == "guide":
            comparisons[f"{regime}-{seed}-{steps}-guide-minus-zero"] = compare(
                results[regime, seed, "zero", steps], results[case])
        if steps == 4:
            comparisons[f"{regime}-{seed}-{field}-4-minus-2"] = compare(
                results[regime, seed, field, 2], results[case])
    return dict(through=through, binary=binary, revision=meta["revision"],
                cases={v.name(k): data[0] for k, data in results.items()},
                comparisons=comparisons, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=GROUPS, required=True)
    options = parser.parse_args()
    try:
        print(json.dumps(review(options.rows, options.through), sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, IndexError, KeyError, ArithmeticError) as exc:
        parser.exit(1, f"magnetic replay failed: {exc}\n")
