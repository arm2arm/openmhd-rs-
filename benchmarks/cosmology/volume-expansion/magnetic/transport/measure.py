"""Recompute source and binding budgets from native synchronized records."""
import argparse
from hashlib import sha256
import json
import lzma
import math
from pathlib import Path
import re
import sys

from cases import cases, command, label

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import magnetic as m
from magnetic import v, require, near

EXTRA = {
    "PAIR": "i evaluations h0 h1 c00 c11 c01 c10 point_work volume_work",
    "OWNER": "i id cross0 cross1 motion transfer opening kinetic closing",
}


def sha(data):
    return sha256(data).hexdigest()


def authenticate(stage):
    controls = json.loads((HERE / "controls.json").read_bytes())
    for group, count in (("lib", 3), ("magn", 8), ("base", 10), ("py", 8)):
        jobs = controls["controls"][group]
        require(len(jobs) == count, "control inventory")
        for r in jobs.values():
            check_receipt(r, r["progress"].encode(), group == "py")
            if group == "py":
                require("Ran 1 test" in r["progress"] and r["progress"].strip().endswith("OK"),
                        "Python control")
            else:
                require("test " + r["args"][4] + " ... ok" in r["progress"]
                        and "1 passed; 0 failed" in r["progress"], "Rust control")
    jobs = json.loads((HERE / "rows" / (stage+".json")).read_bytes())
    require(set(jobs) == set(map(label, cases(stage))), "registered history inventory")
    for case in cases(stage):
        key = label(case)
        r = jobs[key]
        require(r["args"] == command(case)
                and r["inputs"] == {"solver": controls["binary"]}, "invocation "+key)
        packed = (HERE / "rows" / (key+".xz")).read_bytes()
        require(sha(packed) == r["xz_sha256"], "archive hash "+key)
        raw = lzma.decompress(packed)
        check_receipt(r, raw)
        yield case, raw


def check_receipt(row, raw, python=False):
    memory = "1Gi" if python else "2Gi"
    require(row["cpu"] == row["threads"] == 1 and row["memory"] == memory, "job limits")
    arch, cpu, _, ram = row["resources"]
    require((arch, cpu, int(ram)) == ("x86_64", "1", int(memory[0]) << 30), "job resources")
    receipt = row["receipt"].splitlines()
    require(row["output_sha256"] == sha(raw) and receipt[-1] == sha(raw)+"  progress"
            and receipt[-2] == "status 0" and raw.endswith(b"\n"), "output hash or status")
    for path, digest in row["inputs"].items():
        require(digest+"  "+path in receipt, "input hash")
        if python:
            p = HERE.parent if path != "review.py" else HERE.parent.parent
            require(sha((p/path).read_bytes()) == digest, "parent reader identity")
    require(all(v.DIGEST.fullmatch(row[k]) for k in ("command_sha256", "image_sha256")),
            "command or container identity")


def extra(reader, tag, **expected):
    fields = next(reader.lines, "").split()
    keys = EXTRA[tag].split()
    require(len(fields) == len(keys)+1 and fields[0] == tag, "bad record "+tag)
    row = {}
    for key, part in zip(keys, fields[1:]):
        name, _, value = part.partition("=")
        require(key == name, "wrong column "+key)
        if key in v.INTEGER:
            require(re.fullmatch("[0-9]+", value), "bad integer "+key)
            value = int(value)
        else:
            value = float(value)
        require(math.isfinite(value), "nonfinite "+key)
        row[key] = value
    require(all(row[k] == x for k, x in expected.items()), "identity "+tag)
    return row


def initial_axes(r, case):
    """Undo just the prescribed velocity addition for the parent IC checks."""
    s = r.take("STATE", i=0)
    require(v.DIGEST.fullmatch(s["sha"]), "checkpoint identity")
    tau, a = v.clock(case[0], 0, case[3])
    near(s["tau"], tau, "initial clock", 1e-14)
    near(s["a"], a, "initial factor", 1e-14)
    bodies = {key: [r.take(key.upper(), i=0, id=j) for j in range(v.N)] for key in v.SPECIES}
    original, changes = [], []
    for g in bodies["gas"]:
        q = v.gas_q(g)
        y, z = math.tau*g["y"], math.tau*g["z"]
        shift = (0.009*math.sin(y)*math.cos(z), -0.037*v.sinc(1/3)*math.sin(y),
                 -0.024*v.sinc(1/3)*math.sin(z))
        q0 = v.delta(q, shift)
        diff = 0.5*g["mass"]*(v.dot(q, q)-v.dot(q0, q0))
        changes.append(diff)
        original.append(dict(g, **dict(zip(v.P, v.scalar(g["mass"], q0))),
                             energy=g["energy"]-diff))
    near(s["q_max"], max(v.norm(v.gas_q(g)) for g in bodies["gas"]), "initial speed")
    moment = v.sum_vectors([v.vector(g, v.P) for g in bodies["gas"]])
    near(v.norm(moment), 0., "initial momentum")
    near(math.dist(v.vector(s, v.P), moment), 0., "initial momentum record")
    base = dict(s, eg=s["eg"]-math.fsum(changes),
                q_max=max(v.norm(v.gas_q(g)) for g in original))
    check = m.state(base, dict(bodies, gas=original), "offset", m.FIELDS[case[2]])
    check["eg"] += math.fsum(changes)
    return s, bodies, check


def reconstruct(pair, owners, before, after, forces, face, sources, step):
    """Use only the two crossed gathers and independently measured endpoints."""
    (start, old, _), (end, new, _) = before, after
    a = (start["a"]+end["a"])/2
    require(0 < pair["evaluations"] <= v.MAX_COST, "extra integration budget")
    mixed, potential, cross, point = [], [], [], []
    for i, (state, (f, field)) in enumerate(zip((old, new), forces)):
        masses = [g["mass"] for g in state["gas"]]
        phi = [g["phi"] for g in field["gas"]]
        p = [x["cross"+str(i)] for x in owners]
        potential.append([(x+y)*a/2 for x, y in zip(phi, p)])
        c = v.dot(masses, phi)-2*f["u_gas"]
        h = f["u"]-f["u_gas"]-c
        near(pair["h"+str(i)], h, "point binding")
        near(pair[("c00", "c11")[i]], c, "same-time cross")
        cross.append(c)
        point.append(h)
        mixed.append(v.dot(masses, p)-pair[("c01", "c10")[i]])
    near(mixed[0], mixed[1], "crossed gas reciprocity")
    dark = -a*(point[1]-point[0]+(cross[1]-cross[0]+pair["c01"]-pair["c10"])/2)
    near(dark, pair["point_work"], "point-motion work")
    mean = [(x+y)/2 for x, y in zip(*potential)]
    transfer = [0.]*v.N
    for f in face:
        l, h = f["lo"], f["hi"]
        share = f["mass"]*(mean[l]-mean[h])/2
        transfer[l] += share
        transfer[h] += share
    motion, change, error = [], [], []
    for j, (o, g, h) in enumerate(zip(owners, old["gas"], new["gas"])):
        shift = -(h["mass"]+g["mass"])*(potential[1][j]-potential[0][j])/2
        motion.append(shift)
        kinetic = v.kicks({"gas":[g], "dm":[]}, {"gas":[h], "dm":[]},
                          *({"gas":[f["gas"][j]], "dm":[]} for _, f in forces),
                          step["k0"], step["drift"], step["k1"])["gas_work"]
        opening = sources[0][1][j]["e0"]-g["energy"]
        closing = h["energy"]-sources[1][1][j]["e1"]
        for key, expected in (("opening", opening), ("closing", closing), ("kinetic", kinetic-opening),
                              ("transfer", transfer[j]), ("motion", shift)):
            error.append(near(o[key], expected, "owner "+key, 1e-12))
        target = transfer[j]+shift
        error.append(near(opening+closing, target, "integrated owner work", 1e-12))
        change.append(target-kinetic)
    total = math.fsum(motion)+math.fsum(transfer)
    near(pair["volume_work"], total, "geometry plus transfer")
    near(step["gas_work"], total, "gas work")
    ledger = total+dark+a*(forces[1][0]["u"]-forces[0][0]["u"])
    near(ledger, 0., "crossed energy identity")
    raw_defect = ((end["eg"]-start["eg"]) + (end["kd"]-start["kd"])
                  + a*(forces[1][0]["u"]-forces[0][0]["u"])-step["magnetic"])
    near(raw_defect, step["defect"], "actual energy defect")
    near(raw_defect, end["kd"]-start["kd"]-dark, "remaining particle defect")
    metrics = dict(geometry=math.fsum(motion), transfer=math.fsum(transfer), point=dark,
                   gas=total, extra_evaluations=pair["evaluations"], excess=math.fsum(change),
                   abs_excess=math.fsum(map(abs, change)), max_owner_error=max(error),
                   reciprocity=mixed[1]-mixed[0], binding_error=ledger)
    return change, metrics


def mechanical(after, change):
    """Remove only the separately checked nonkinetic work for the parent kick oracle."""
    s, bodies, data = after
    gas = []
    for g, delta in zip(bodies["gas"], change):
        base = dict(g, energy=g["energy"]-delta,
                    pressure=g["pressure"]-(v.GAMMA-1)*delta/g["volume"])
        require(base["pressure"] > 0, "counterfactual pressure")
        gas.append(base)
    total = math.fsum(change)
    return (dict(s, eg=s["eg"]-total), dict(bodies, gas=gas), dict(data, eg=data["eg"]-total))


def reread(raw, case):
    regime, seed, field, n, work = case
    restart = n == 4
    main = case[:4]
    r = m.Records(raw)
    header = r.take("CASE", version=3 if work else 2, regime=regime, seed=seed, pm=30, steps=n,
                    restart=int(restart), refine=0, field=field)
    near(header["guide"], m.FIELDS[field], "field", 1e-14)
    states = [initial_axes(r, case) if seed == "axes" else r.state(main, 0)]
    samples, records, budgets = [], [], []
    replay_error = []
    for i in range(1, n+1):
        forces = [(r.take("FORCE", i=i, side=k), r.field(i, k)) for k in ("open", "close")]
        if samples:
            m.matched_force(samples[-1], forces[0])
        else:
            samples.append(forces[0])
        samples.append(forces[1])
        sources = [r.source(i, k) for k in ("open", "close")]
        stages = [r.take("STAGE", i=i, side=k) for k in ("predictor", "corrector")]
        faces = [r.take("FACE", i=i) for _ in range(3*v.N)]
        if work:
            pair = extra(r, "PAIR", i=i)
            owners = [extra(r, "OWNER", i=i, id=j) for j in range(v.N)]
        row = r.take("STEP", i=i)
        before, after = states[-1], r.state(main, i)
        states.append(after)
        target, kinetic = after, row
        if work:
            change, totals = reconstruct(pair, owners, before, after, forces, faces, sources, row)
            budgets.append(totals)
            target = mechanical(after, change)
            kinetic = dict(row, gas_work=row["gas_work"]-totals["excess"],
                           defect=row["defect"]-totals["excess"])
        checked = m.interval(main, before, target, forces, sources, stages, faces, kinetic)
        actual = after[2]["eg"]-before[2]["eg"]-checked["magnetic"]
        dark = after[2]["kd"]-before[2]["kd"]
        error = abs(actual-row["gas_work"]) + abs(dark-row["dm_work"])
        require(error <= v.BUDGET, "source budget")
        replay_error.append(error)
        records.append(dict(row, entropy=v.local_entropy(before[1]["gas"], after[1]["gas"]),
                            gas_kinetic_work=kinetic["gas_work"], volume_error=checked["volume_error"],
                            replay_mass_error=checked["replay_mass_error"],
                            target_to_curl=checked["incidence"]["target_to_curl_max"],
                            drift_magnetic=checked["stage"]["drift_magnetic_change"]))
    ids = [s["sha"] for s, _, _ in states]
    require(len(set(ids)) == n+1, "repeated state digest")
    if restart:
        r.take("RESTART", start=n//2, rows=n//2, middle=ids[n//2], final=ids[-1])
    end = r.take("END", steps=n)
    require(next(r.lines, None) is None, "trailing output")
    require(0 <= end["seconds"] <= 900 and 0 < end["rss_kib"] <= 2**21, "run resource limit")
    for key in (*v.TOTALS, "magnetic"):
        near(end[key], math.fsum(s[key] for s in records), "cumulative "+key)
    for k in ("work_error", "mass_error"):
        require(0 <= end[k] <= v.BUDGET and math.fsum(s[k] for s in records) <= v.BUDGET,
                "cumulative "+k)
    require(math.fsum(replay_error) <= v.BUDGET and
            math.fsum(s["replay_mass_error"] for s in records) <= v.BUDGET, "replay budgets")

    def energy(index):
        s, _, data = states[index]
        return data["eg"]+data["kd"]+s["a"]*samples[index][0]["u"]

    change = energy(-1)-energy(0)
    defect = change-end["expansion"]-end["magnetic"]
    near(end["defect"], defect, "cumulative defect")
    near(end["closure"], defect-end["defect"], "endpoint closure")
    require(abs(end["closure"]) <= v.ENERGY, "closed arithmetic")
    gas = states[-1][1]["gas"]
    initial = states[0][1]["gas"]
    displacement = [max(abs(math.remainder(g[k]-h[k], 1)) for g, h in zip(gas, initial))
                    for k in v.XYZ]
    if seed != "uniform":
        force = v.norm(v.vector(samples[0][0], ("gx", "gy", "gz")))
        shift = max(x["volume_change"] for _, _, x in states[1:])
        require(min(force, shift, end["transported"]) > v.BUDGET, "inactive volume test")
        if seed == "axes":
            require(min(displacement) > v.BUDGET, "missing three-axis motion")
    else:
        expected = (states[-1][0]["a"]-states[0][0]["a"])*m.FIELDS[field]**2/2
        near(end["magnetic"], expected, "homogeneous magnetic source")
        if expected:
            near(end["magnetic"]/expected, 1., "relative homogeneous source", v.BUDGET)
    summary = dict(end, checkpoints=ids, displacement=displacement,
                   pressure_min=min(s["p_min"] for s, _, _ in states),
                   entropy_change=states[-1][0]["entropy"]-states[0][0]["entropy"],
                   local_entropy=v.local_entropy(initial, gas),
                   heat=math.fsum(g["pressure"]*g["volume"]/(v.GAMMA-1) for g in gas),
                   magnetic_energy=states[-1][0]["eb"],
                   divergence=[max(s[k] for s, _, _ in states) for k in m.DIV],
                   max_net=max(f["net"] for f, _ in samples),
                   max_momentum=max(v.norm(v.vector(s, v.P)) for s, _, _ in states),
                   max_gcl=max(s["gcl"] for s in records),
                   max_incidence=max(s["volume_error"] for s in records),
                   max_curl_difference=max(s["target_to_curl"] for s in records),
                   drift_magnetic=math.fsum(s["drift_magnetic"] for s in records),
                   kinetic=math.fsum(s["gas_kinetic_work"] for s in records),
                   gas_work=math.fsum(s["gas_work"] for s in records),
                   dm_work=math.fsum(s["dm_work"] for s in records),
                   face_estimate=math.fsum(s["face_work"] for s in records),
                   max_replay_error=max(replay_error),
                   max_field_change=max(math.dist(v.scalar(1/math.sqrt(states[-1][0]["a"]),
                                                         v.vector(g, m.B)),
                                                  (0., m.FIELDS[field], 0.)) for g in gas))
    if budgets:
        summary["work"] = {k: math.fsum(b[k] for b in budgets) for k in
                           ("geometry", "transfer", "point", "gas", "excess", "abs_excess")}
        summary["max_abs"] = {k: max(abs(b[k]) for b in budgets) for k in
                              ("extra_evaluations", "max_owner_error", "reciprocity", "binding_error")}
        near(summary["work"]["gas"], summary["gas_work"], "cumulative volume work")
        near(summary["work"]["point"]+defect, summary["dm_work"], "cumulative point work")
    return summary, states, samples


def archived(raw, case):
    """Use the unmodified reader and compare with the original published history."""
    key = "-".join(map(str, case[:4]))
    old = json.loads((HERE.parent/"through-d.json").read_bytes())["cases"][key]
    now, _ = m.read(raw, case[:4])
    result = {}
    for group in ("states", "forces"):
        require(len(now[group]) == len(old[group]), "old record count")
        bound = 0.
        for a, b in zip(now[group], old[group]):
            require(set(a) == set(b), "old columns")
            for k, x in a.items():
                if k == "sha":
                    continue
                if isinstance(x, str):
                    require(x == b[k], "old label")
                else:
                    tol = 1e-14 if k in ("a", "tau") else v.FORCE_TOL if group == "forces" else v.ENERGY
                    bound = max(bound, near(x, b[k], "original "+k, tol))
        result[group+"_max_abs"] = bound
    near(now["totals"]["defect"], old["totals"]["defect"], "original defect")
    result["same_state_digests"] = [s["sha"] == t["sha"]
                                    for s, t in zip(now["states"], old["states"])]
    result["same_restart_digests"] = now["restart"] == old["restart"]
    return result


def compare(first, second):
    (a, old, f), (b, new, g) = first, second
    gas, trial = old[-1][1]["gas"], new[-1][1]["gas"]
    require(old[0][1] == new[0][1] and f[0] == g[0], "matched initial data and gravity")
    near(old[-1][0]["a"], new[-1][0]["a"], "matched final epoch", 1e-14)
    near(old[-1][0]["tau"], new[-1][0]["tau"], "matched final time", 1e-14)
    result = {k: b[k]-a[k] for k in ("heat", "entropy_change", "magnetic_energy",
                                      "defect", "kinetic", "magnetic", "drift_magnetic")}
    result["max_dB"] = max(math.dist(v.vector(x, m.B), v.vector(y, m.B)) for x, y in zip(gas, trial))
    result["max_dp_relative"] = max(abs(y["pressure"]/x["pressure"]-1) for x, y in zip(gas, trial))
    result["max_dq"] = max(math.dist(v.gas_q(x), v.gas_q(y)) for x, y in zip(gas, trial))
    result["max_drho_relative"] = max(abs(y["mass"]*x["volume"]/(y["volume"]*x["mass"])-1)
                                      for x, y in zip(gas, trial))
    result["force"] = v.sites(f[-1][1], g[-1][1], old[-1][1], new[-1][1])
    return result


def replay(stage):
    data, original = {}, {}
    for name in (("reference",) if stage == "reference" else ("reference", "compare")):
        for case, raw in authenticate(name):
            if case[1] == "offset" and not case[-1]:
                original[label(case)] = archived(raw, case)
            data[case] = reread(raw, case)
    pairs = {}
    for case, first in data.items():
        for other in ((*case[:4], True), (*case[:3], 4, case[-1])):
            if other in data and other != case:
                pairs[label(case)+"_to_"+label(other)] = compare(first, data[other])
    return dict(cases={label(c): x[0] for c, x in data.items()}, comparisons=pairs, original=original,
                **{"pass": True})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("reference", "compare"))
    print(json.dumps(replay(parser.parse_args().stage), indent=2, sort_keys=True, allow_nan=False))
