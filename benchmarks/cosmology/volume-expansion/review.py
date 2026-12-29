#!/usr/bin/env python3
"""Replay the three-dimensional volume TreePM histories with scalar arithmetic."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re

N, GAMMA, DURATION = 27, 5 / 3, 1 / 1024
MASS = 3 / (8 * math.pi)
GAS, DM = 0.16 * MASS, 0.84 * MASS
PRESSURE = GAS * 0.25**2 / GAMMA
SCOPES = ("static-uniform", "static", "expanding-uniform", "expanding")
SPECIES = ("gas", "dm")
XYZ, P, Q = "xyz", ("px", "py", "pz"), ("qx", "qy", "qz")
FORCE_TOL, BUDGET, ENERGY = 2e-11, 1e-10, 1e-11
MAX_COST = 500_000_000
DIGEST = re.compile("[0-9a-f]{64}")
TOTALS = ("work_error", "mass_error", "transported", "expansion", "defect")
COLUMNS = {
    "CASE": "version regime seed pm steps restart refine",
    "STATE": ("i sha tau a mg md px py pz eg kd rho_min p_min p_phys_min rho_error p_error "
              "q_max entropy volume_change gas_cos gas_sin dm_cos dm_sin"),
    "GAS": "i id x y z cx cy cz volume width mass px py pz energy pressure",
    "DM": "i id x y z mass qx qy qz",
    "FORCE": ("i side nodes entries evaluations pm_energy diagonal short_gas short_cross short_points "
              "u u_gas half_m_phi gx gy gz dx dy dz net a_max"),
    "FIELD": "i side species id x y z phi",
    "FACE": "i lo hi ix iy iz mass volume",
    "STEP": "i k0 drift k1 gas_work dm_work work_error transported face_work mass_error gcl expansion defect",
    "RESTART": "start rows middle final",
    "REFINE": "status evaluations gas_rms gas_max dm_rms dm_max du u half_m_phi net identity",
    "END": "steps work_error mass_error transported expansion defect closure seconds rss_kib",
}
INTEGER = set("version pm steps restart refine i id nodes entries evaluations lo hi ix iy iz start rows rss_kib".split())
TEXT = set("regime seed sha side species middle final status".split())


def require(ok, label):
    if not ok:
        raise ValueError(label)


def near(x, y, label, tol=ENERGY):
    require(math.isfinite(x) and math.isfinite(y) and abs(x - y) <= tol,
            f"{label}: {x} vs {y}")
    return abs(x - y)


def vector(row, keys=XYZ):
    return tuple(row[k] for k in keys)


def sum_vectors(rows):
    return tuple(map(math.fsum, zip(*rows)))


def norm(v):
    return math.hypot(*v)


def dot(a, b):
    return math.fsum(x*y for x, y in zip(a, b))


def delta(a, b):
    return tuple(x-y for x, y in zip(a, b))


def scalar(x, v):
    return tuple(x*y for y in v)


def sinc(x):
    return math.sin(math.pi * x) / (math.pi * x)


def clock(regime, i, steps):
    """Absolute drift time and scale factor. EdS H0=1 has dτ=da/a^(3/2)."""
    if regime == "static":
        return DURATION*i/steps, 1.
    end = (2 - DURATION/2)**-2
    a = 0.25 * (end/0.25)**(i/steps)
    return 2 * (2 - 1/math.sqrt(a)), a


def factors(regime, i, steps):
    t0, a = clock(regime, i-1, steps)
    t1, b = clock(regime, i, steps)
    if regime == "static":
        return (t1-t0)/2, t1-t0, (t1-t0)/2
    root = (a*b)**0.25
    return 2*(root-math.sqrt(a)), t1-t0, 2*(math.sqrt(b)-root)


def initial(seed, j):
    label = (j % 3, j//3 % 3, j//9)
    site = tuple((n + 0.5)/3 for n in label)
    point = [n/3 for n in label]
    f, speed = 1., 0.
    if seed == "offset":
        f += 0.08*sinc(1/3)*math.cos(math.tau*site[0])
        speed = -0.06*sinc(1/3)*math.sin(math.tau*site[0])
        point[0] = (point[0] - 0.06*math.sin(math.tau*point[0]-1)/math.tau) % 1.
    m, p = GAS*f/N, PRESSURE*f**GAMMA
    gas = dict(zip(XYZ, site), cx=site[0], cy=site[1], cz=site[2], width=1/3, volume=1/N,
               mass=m, px=m*speed, py=0., pz=0., pressure=p,
               energy=p/((GAMMA-1)*N) + 0.5*m*speed**2)
    dm = dict(zip(XYZ, point), mass=DM/N, qx=0., qy=0., qz=0.)
    return gas, dm


def mode(rows, gas):
    # The gas signal integrates a constant density across the actual x interval.
    # A point sample at the cell centre omits this time-dependent factor.
    def term(r, trig):
        x = r["cx" if gas else "x"]
        w = sinc(r["width"]) if gas else 1.
        return r["mass"] * w * trig(math.tau*x)
    mass = math.fsum(r["mass"] for r in rows)
    return tuple(2*math.fsum(term(r, f) for r in rows)/mass for f in (math.cos, math.sin))


def geometry(gas):
    # Rebuild each product cell from its two bisectors on each periodic axis.
    for j, g in enumerate(gas):
        widths = []
        for axis, stride in zip(XYZ, (1, 3, 9)):
            k = j//stride % 3
            lo = gas[j + (2 if k == 0 else -1)*stride][axis] - (k == 0)
            hi = gas[j + (-2 if k == 2 else 1)*stride][axis] + (k == 2)
            x = g[axis]
            near(x, gas[k*stride][axis], "product planes")
            require(lo < x < hi and 0 <= x < 1, "generator order")
            widths.append((hi-lo)/2)
            near(g["c"+axis], (lo + 2*x + hi)/4, "cell centroid")
        near(g["width"], widths[0], "cell width")
        near(g["volume"], math.prod(widths), "cell volume")
    near(math.fsum(r["volume"] for r in gas), 1., "periodic volume")


def gas_q(g):
    return scalar(1/g["mass"], vector(g, P))


def check_state(state, bodies, seed):
    gas, dm = bodies["gas"], bodies["dm"]
    geometry(gas)
    if state["i"] == 0:
        for i in range(N):
            for r, expected in zip((gas[i], dm[i]), initial(seed, i)):
                for name, value in expected.items():
                    near(r[name], value, f"initial {name}")
    require(all(r["mass"] > 0 and r["volume"] > 0 and r["pressure"] > 0 for r in gas),
            "positive gas state")
    for d in dm:
        require(all(0 <= x < 1 for x in vector(d)), "point position")
        near(d["mass"]/(DM/N), 1., "particle mass", BUDGET)
    for r in gas:
        p = (GAMMA-1) * (r["energy"] - dot(vector(r, P), gas_q(r))/2) / r["volume"]
        require(p > 0, "positive recovered pressure")
        near(p/r["pressure"], 1., "ideal gas pressure", BUDGET)
    mg, md = (math.fsum(r["mass"] for r in rows) for rows in (gas, dm))
    near(mg/GAS, 1., "gas mass", BUDGET)
    near(md/DM, 1., "dark matter mass", BUDGET)
    moment = sum_vectors([vector(r, P) for r in gas] +
                         [scalar(d["mass"], vector(d, Q)) for d in dm])
    require(max(norm(moment), norm(vector(state, P))) <= BUDGET, "total momentum")
    near(state["mg"]/GAS, 1., "reported gas mass", BUDGET)
    near(state["md"]/DM, 1., "reported particle mass", BUDGET)
    rho = [r["mass"]/r["volume"] for r in gas]
    pressures = [r["pressure"] for r in gas]
    entropy = math.fsum(g["mass"]*(math.log(g["pressure"])-GAMMA*math.log(d))
                        for g, d in zip(gas, rho)) / mg
    data = dict(zip(P, moment), mg=mg, md=md, eg=math.fsum(g["energy"] for g in gas),
                kd=math.fsum(d["mass"]*dot(vector(d, Q), vector(d, Q))/2 for d in dm),
                rho_min=min(rho), p_min=min(pressures), p_phys_min=min(pressures)/state["a"]**5,
                rho_error=max(abs(d/GAS-1) for d in rho),
                p_error=max(abs(p/PRESSURE-1) for p in pressures),
                q_max=max([norm(gas_q(g)) for g in gas]+[norm(vector(d, Q)) for d in dm]),
                entropy=entropy, volume_change=max(abs(N*g["volume"]-1) for g in gas))
    for label in SPECIES:
        data[label+"_cos"], data[label+"_sin"] = mode(bodies[label], label == "gas")
    for k, expected in data.items():
        near(state[k], expected, "state "+k)
    if seed == "uniform":
        require(max(abs(d[k]) for d in (data, state) for k in ("rho_error", "p_error", "q_max"))
                <= BUDGET, "homogeneous evolution")
    return data


def aggregate(field, bodies):
    forces = {key: sum_vectors([scalar(b["mass"], vector(f))
                                for b, f in zip(bodies[key], field[key])]) for key in SPECIES}
    energies = {key: math.fsum(b["mass"]*f["phi"]/2
                               for b, f in zip(bodies[key], field[key])) for key in SPECIES}
    return dict(zip(("gx", "gy", "gz"), forces["gas"]),
                **dict(zip(("dx", "dy", "dz"), forces["dm"])),
                net=norm(sum_vectors(forces.values())), half_m_phi=math.fsum(energies.values()),
                a_max=max(norm(vector(f)) for rows in field.values() for f in rows))


def check_force(summary, field, bodies, seed):
    require(N <= summary["entries"] <= summary["nodes"] <= 1_000_000
            and 0 < summary["evaluations"] <= MAX_COST, "field resource budget")
    values = aggregate(field, bodies)
    for k, expected in values.items():
        near(summary[k], expected, "force "+k, FORCE_TOL)
    require(max(summary["net"], values["net"]) <= FORCE_TOL, "reciprocal force")
    u = math.fsum(summary[k] for k in ("pm_energy", "short_gas", "short_cross", "short_points"))
    u -= summary["diagonal"]
    near(summary["u"], u, "potential decomposition", FORCE_TOL)
    near(summary["u"], values["half_m_phi"], "potential derivative", FORCE_TOL)
    near(summary["u"], summary["half_m_phi"], "reported potential identity", FORCE_TOL)
    if seed == "uniform":
        require(max(values["a_max"], summary["a_max"]) <= BUDGET, "homogeneous force")
    return values


def face_keys():
    for i in range(N):
        for k, stride in enumerate((1, 3, 9)):
            wrap = i//stride % 3 == 2
            j = i + (-2 if wrap else 1)*stride
            image = [0, 0, 0]
            image[k] = -int(wrap)
            yield (min(i, j), max(i, j), *image)


def faces(rows, old, new, opened, closed, a, b):
    """The low owner loses a positive mass flux and gains a positive sweep."""
    keys = set(face_keys())
    mass, volume, work = [[] for _ in old], [[] for _ in old], []
    phi = [(a*x["phi"] + b*y["phi"])/2 for x, y in zip(opened, closed)]
    for face in rows:
        key = vector(face, ("lo", "hi", "ix", "iy", "iz"))
        require(key in keys, "duplicate, missing or misoriented face")
        keys.remove(key)
        left, right = key[:2]
        for j, sign in ((left, -1), (right, 1)):
            mass[j].append(sign*face["mass"])
            volume[j].append(-sign*face["volume"])
        work.append(face["mass"]*(phi[left]-phi[right]))
    require(not keys, "incomplete face coverage")
    error, gcl = [], []
    for i, (x, y) in enumerate(zip(old, new)):
        error.append(abs(y["mass"] - x["mass"] - math.fsum(mass[i])))
        gcl.append(abs(y["volume"] - x["volume"] - math.fsum(volume[i])))
    require(max(gcl) <= 1e-12, "volume incidence")
    return dict(mass_error=math.fsum(error), face_work=math.fsum(work),
                transported=math.fsum(abs(f["mass"]) for f in rows), volume_error=max(gcl))


def kicks(old, new, opened, closed, k0, drift, k1):
    """Use each pre-opening and post-closing velocity to infer both impulse works."""
    work = {}
    for key in SPECIES:
        values = []
        for x, y, g, h in zip(old[key], new[key], opened[key], closed[key]):
            q0, q1 = (gas_q(x), gas_q(y)) if key == "gas" else (vector(x, Q), vector(y, Q))
            dv0, dv1 = scalar(k0, vector(g)), scalar(k1, vector(h))
            v = tuple(a+b for a, b in zip(q0, dv0))
            values.append(x["mass"]*(dot(q0, dv0)+dot(dv0, dv0)/2))
            values.append(y["mass"]*(dot(q1, dv1)-dot(dv1, dv1)/2))
            if key == "dm":
                for j, coord in enumerate(XYZ):
                    near(q1[j], v[j]+dv1[j], "particle kick")
                    near(math.remainder(y[coord]-x[coord]-v[j]*drift, 1.), 0., "particle drift")
        work[key+"_work"] = math.fsum(values)
    return work


def planes(old, new, opened, k0, drift):
    """One volume-weighted post-kick velocity per coordinate plane, no Lloyd iteration."""
    for axis, stride, p in zip(XYZ, (1, 3, 9), P):
        for plane in range(3):
            members = [j for j in range(N) if j//stride % 3 == plane]
            v = math.fsum(old[j]["volume"]*(old[j][p]/old[j]["mass"]+k0*opened[j][axis])
                          for j in members) / math.fsum(old[j]["volume"] for j in members)
            for j in members:
                near(math.remainder(new[j][axis]-old[j][axis]-drift*v, 1.), 0., "plane drift")


def sites(base, other, old, new):
    """Pair by permanent ID. The weighting uses the base gas/point masses."""
    result = {}
    for key in SPECIES:
        change = [delta(vector(y), vector(x)) for x, y in zip(base[key], other[key])]
        weights = [x["mass"] for x in old[key]]
        mass = math.fsum(weights)
        result[key] = dict(
            rms=math.sqrt(math.fsum(dot(v, v) for v in change)/N),
            maximum=max(abs(v) for row in change for v in row),
            weighted_rms=math.sqrt(math.fsum(w*dot(v, v) for w, v in zip(weights, change))/mass),
            weighted_vector=scalar(1/mass, sum_vectors([scalar(m, v) for m, v in zip(weights, change)])),
            force_delta=delta(*[sum_vectors([scalar(x["mass"], vector(f))
                                            for x, f in zip(rows[key], field[key])])
                                for rows, field in ((new, other), (old, base))]))
    return result


def refinement(row, base, fine, bodies, u):
    if row["status"] == "budget":
        return {"status": "budget", "measured": False}
    require(row["status"] == "ok" and 0 < row["evaluations"] <= MAX_COST,
            "refinement work or status")
    result = sites(base, fine, bodies, bodies)
    agg = aggregate(fine, bodies)
    for key in SPECIES:
        near(row[key+"_rms"], result[key]["rms"], key+" refinement RMS", FORCE_TOL)
        near(row[key+"_max"], result[key]["maximum"], key+" refinement max", FORCE_TOL)
    for k in ("net", "half_m_phi"):
        near(row[k], agg[k], "refined "+k, FORCE_TOL)
    near(row["identity"], row["u"]-agg["half_m_phi"], "refined identity", FORCE_TOL)
    near(row["du"], row["u"]-u, "refined energy change", FORCE_TOL)
    require(max(agg["net"], abs(row["net"]), abs(row["identity"]),
                abs(row["u"]-agg["half_m_phi"])) <= FORCE_TOL, "refined field")
    return dict(row, measured=True, sites=result)


def growth(first, last):
    out = {}
    for key in SPECIES:
        c, s = vector(first, (key+"_cos", key+"_sin"))
        d, t = vector(last, (key+"_cos", key+"_sin"))
        require(math.hypot(c, s) > 0, "missing offset mode")
        out[key] = dict(amplitude_ratio=math.hypot(d, t)/math.hypot(c, s),
                        phase_change=math.atan2(c*t-s*d, c*d+s*t))
    return out


class Records:
    def __init__(self, raw):
        self.lines = iter(raw.decode("ascii").splitlines())

    def take(self, tag, **expected):
        fields = next(self.lines, "").split()
        names = COLUMNS[tag].split()
        if tag == "REFINE" and fields == ["REFINE", "status=budget"]:
            return dict(status="budget")
        require(len(fields) == len(names)+1 and fields[0] == tag, "bad record "+tag)
        row = {}
        for name, part in zip(names, fields[1:]):
            key, eq, value = part.partition("=")
            require(name == key and eq and value, tag+" column "+name)
            if name in INTEGER:
                require(re.fullmatch("-?[0-9]+", value), tag+" integer "+name)
                value = int(value)
            elif name not in TEXT:
                value = float(value)
                require(math.isfinite(value), "nonfinite "+tag+" "+name)
            row[name] = value
        require(all(row[k] == v for k, v in expected.items()), tag+" identity")
        return row

    def state(self, case, i):
        regime, seed, _, steps = case
        s = self.take("STATE", i=i)
        require(DIGEST.fullmatch(s["sha"]), "state digest")
        tau, a = clock(regime, i, steps)
        near(s["tau"], tau, "drift clock", 1e-14)
        near(s["a"], a, "scale factor", 1e-14)
        bodies = {key: [self.take(key.upper(), i=i, id=j) for j in range(N)] for key in SPECIES}
        checked = check_state(s, bodies, seed)
        return s, bodies, checked

    def field(self, i, side):
        return {key: [self.take("FIELD", i=i, side=side, species=key, id=j)
                      for j in range(N)] for key in SPECIES}


def local_entropy(old, new):
    def specific(g):
        return math.log(g["pressure"]) - GAMMA*math.log(g["mass"]/g["volume"])
    changes = [specific(y)-specific(x) for x, y in zip(old, new)]
    return dict(minimum=min(changes), maximum=max(changes), negative=sum(v < 0 for v in changes),
                weighted_l1=math.fsum(abs(v)*x["mass"] for x, v in zip(old, changes))/GAS)


def check_step(row, state, bodies, origin, target, opened, closed, transfers, case):
    i = row["i"]
    for k, expected in zip(("k0", "drift", "k1"), factors(case[0], i, case[3])):
        near(row[k], expected, "analytic "+k, 1e-14)
    require(0 <= row["gcl"] <= 1e-12 and min(row[k] for k in TOTALS[:3]) >= 0, "GCL or absolute errors")
    before, after = state
    x, y = bodies
    a, b = before["a"], after["a"]
    near(after["tau"]-before["tau"], row["drift"], "step drift", 1e-14)
    u, v = origin["u"], target["u"]
    src = kicks(x, y, opened, closed, row["k0"], row["drift"], row["k1"])
    planes(x["gas"], y["gas"], opened["gas"], row["k0"], row["drift"])
    flow = faces(transfers, x["gas"], y["gas"], opened["gas"], closed["gas"], a, b)
    for k in ("gas_work", "dm_work"):
        near(row[k], src[k], "signed "+k)
    for k in ("mass_error", "transported", "face_work"):
        near(row[k], flow[k], "face "+k)
    deg, dkd = (after[k]-before[k] for k in ("eg", "kd"))
    error = abs(deg-src["gas_work"]) + abs(dkd-src["dm_work"])
    for source in (src, row):
        near(deg, source["gas_work"], "gas work identity", BUDGET)
        near(dkd, source["dm_work"], "particle work identity", BUDGET)
    near(row["expansion"], (b-a)*(u+v)/2, "expansion work")
    near(row["defect"], deg+dkd+(a+b)*(v-u)/2, "energy defect")
    return dict(row, replay_mass_error=flow["mass_error"], replay_work_error=error,
                volume_error=flow["volume_error"], entropy=local_entropy(x["gas"], y["gas"]),
                gas_work_delta=flow["face_work"]-src["gas_work"],
                gas_energy_change=deg, dm_kinetic_change=dkd, weighted_binding_change=b*v-a*u)


def read(raw, case):
    """Return compact diagnostics and the matched, independently checked boundaries."""
    regime, seed, pm, steps = case
    special = seed == "offset" and (pm, steps) == (30, 4)
    r = Records(raw)
    r.take("CASE", version=1, regime=regime, seed=seed, pm=pm, steps=steps,
           restart=int(special), refine=int(special))
    states, records, samples = [r.state(case, 0)], [], []
    for i in range(1, steps+1):
        opener = r.take("FORCE", i=i, side="open")
        opened = r.field(i, "open")
        closer = r.take("FORCE", i=i, side="close")
        closed = r.field(i, "close")
        transfers = [r.take("FACE", i=i) for _ in range(3*N)]
        step = r.take("STEP", i=i)
        states.append(r.state(case, i))
        before, after = states[-2:]
        check_force(opener, opened, before[1], seed)
        check_force(closer, closed, after[1], seed)
        if i == 1:
            samples.append((opener, opened))
        else:
            previous, prior = samples[-1]
            for k in opener.keys() - {"i", "side"}:
                near(opener[k], previous[k], "continuous "+k, FORCE_TOL)
            for key in SPECIES:
                for x, y in zip(opened[key], prior[key]):
                    for k in ("x", "y", "z", "phi"):
                        near(x[k], y[k], "continuous field", FORCE_TOL)
        samples.append((closer, closed))
        records.append(check_step(step, (before[0], after[0]), (before[1], after[1]),
                                  opener, closer, opened, closed, transfers, case))
    result = {}
    if special:
        result["restart"] = r.take("RESTART", start=steps//2, rows=steps//2,
                                   middle=states[steps//2][0]["sha"], final=states[-1][0]["sha"])
        fine = r.take("REFINE")
        field = r.field(steps, "refine") if fine["status"] == "ok" else None
        result["refinement"] = refinement(fine, samples[-1][1], field, states[-1][1], samples[-1][0]["u"])
    end = r.take("END", steps=steps)
    require(next(r.lines, None) is None, "trailing output")
    require(0 <= end["seconds"] <= 900 and 0 < end["rss_kib"] <= 2**21, "run resource limit")
    for k in TOTALS:
        near(end[k], math.fsum(s[k] for s in records), "accumulated "+k)
    for k in ("work_error", "mass_error"):
        require(0 <= end[k] <= BUDGET and math.fsum(s[k] for s in records) <= BUDGET,
                "cumulative "+k)
    require(math.fsum(s["replay_mass_error"] for s in records) <= BUDGET, "replayed mass error")
    initial_state, final_state = states[0][0], states[-1][0]
    def energy(index):
        s, _, checked = states[index]
        return checked["eg"] + checked["kd"] + s["a"]*samples[index][0]["u"]
    change = energy(-1)-energy(0)
    closure = change - math.fsum(s["defect"]+s["expansion"] for s in records)
    near(end["closure"], closure, "reported closure")
    near(change, end["defect"]+end["expansion"], "endpoint ledger")
    require(max(abs(closure), abs(end["closure"])) <= ENERGY, "endpoint energy identity")
    require(len({s["sha"] for s, _, _ in states}) == steps+1, "repeated state digest")
    if seed == "offset":
        force = norm(vector(samples[0][0], ("gx", "gy", "gz")))
        actual = aggregate(samples[0][1], states[0][1])
        shift = max(s["volume_change"] for _, _, s in states[1:])
        require(min(force, norm(vector(actual, ("gx", "gy", "gz"))), shift,
                    end["transported"]) > BUDGET, "inactive offset experiment")
        result["growth"] = growth(initial_state, final_state)
    result.update(states=[s for s, _, _ in states], forces=[f for f, _ in samples],
                  steps=records, totals=end, replay_closure=closure, energy_change=change,
                  signed_face_minus_kick=math.fsum(s["gas_work_delta"] for s in records),
                  absolute_face_minus_kick=math.fsum(abs(s["gas_work_delta"]) for s in records))
    return result, [(s, bodies, f, fields) for (s, bodies, _), (f, fields) in zip(states, samples)]


def compare(base, other):
    """Signed differences are always second minus first, at common epochs."""
    (left, old), (right, new) = base, other
    stride, remainder = divmod(len(new)-1, len(old)-1)
    require(stride >= 1 and not remainder, "unmatched endpoints")
    matched = []
    for i, (s0, x, f0, gx) in enumerate(old):
        s1, y, f1, gy = new[i*stride]
        for k in ("a", "tau"):
            near(s0[k], s1[k], "common "+k, 1e-14)
        record = dict(tau=s0["tau"], a=s0["a"], sites=sites(gx, gy, x, y))
        for k in ("gas_cos", "gas_sin", "dm_cos", "dm_sin", "eg", "kd", "p_min", "p_phys_min",
                  "rho_min", "entropy", "volume_change"):
            record[k] = s1[k]-s0[k]
        for k in ("u", "u_gas", "pm_energy", "diagonal", "short_gas", "short_cross", "short_points"):
            record[k] = f1[k]-f0[k]
        record["energy"] = record["eg"] + record["kd"] + s0["a"]*record["u"]
        matched.append(record)
    changes = {k: math.fsum(s[k] for s in right["steps"])-math.fsum(s[k] for s in left["steps"])
               for k in ("expansion", "defect", "gas_work", "dm_work", "face_work", "gas_work_delta")}
    return dict(boundaries=matched, integrated=changes, growth={
        key: {k: right["growth"][key][k]-left["growth"][key][k]
              for k in ("amplitude_ratio", "phase_change")} for key in SPECIES})


def cases(through):
    require(through in SCOPES, "unknown protocol scope")
    for regime in ("static", "expanding"):
        yield regime, "uniform", 30, 2
        if through == regime+"-uniform":
            return
        for pm, steps in ((30, 2), (30, 4), (33, 4)):
            yield regime, "offset", pm, steps
        if through == regime:
            return


def name(case):
    return "-".join(map(str, case))


def arguments(case):
    args = ["timeout", "900", "./solver", *map(str, case)]
    if case[1:] == ("offset", 30, 4):
        args.extend(("--restart", "--refine"))
    return args


def receipt(directory, case, run, binary):
    label = name(case)
    require(run["args"] == arguments(case) and run["inputs"] == {"solver": binary}
            and run["cpu"] == run["threads"] == 1 and run["memory"] == "2Gi"
            and run["return_code"] == 0 and run["trailing_lfs_removed"] in (0, 1),
            "command or resource request "+label)
    arch, cpu, _, memory = run["resources"]
    require((arch, cpu, memory) == ("x86_64", "1", "2147483648"), "observed resources "+label)
    compression = run.get("compression")
    require(compression in (None, "gzip"), "unknown compression")
    packed = (directory / (label+(".txt.gz" if compression else ".txt"))).read_bytes()
    require(sha256(packed).hexdigest() == run["archived_sha256"], "archive hash "+label)
    raw = gzip.decompress(packed) if compression else packed
    require(sha256(raw+b"\n"*run["trailing_lfs_removed"]).hexdigest() == run["output_sha256"],
            "output hash "+label)
    return raw


def unique(pairs):
    d = dict(pairs)
    require(len(d) == len(pairs), "duplicate receipt key")
    return d


def review(directory, through):
    meta = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = meta["binaries"]["volume-expansion"]
    require(DIGEST.fullmatch(binary) and re.fullmatch("[a-f0-9]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "source or build identity")
    results = {}
    for case in cases(through):
        raw = receipt(directory, case, meta["runs"][name(case)], binary)
        results[case] = read(raw, case)
    comparisons = {}
    for regime in ("static", "expanding"):
        if (regime, "offset", 30, 4) in results:
            def at(pm, steps):
                return results[regime, "offset", pm, steps]
            comparisons[regime] = dict(clock_2_to_4=compare(at(30, 2), at(30, 4)),
                                       pm_30_to_33=compare(at(30, 4), at(33, 4)))
    return dict(through=through, binary=binary, revision=meta["revision"],
                cases={name(k): v[0] for k, v in results.items()}, comparisons=comparisons, passed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=SCOPES, required=True)
    args = parser.parse_args()
    print(json.dumps(review(args.rows, args.through), sort_keys=True, indent=2, allow_nan=False))
