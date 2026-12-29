#!/usr/bin/env python3
"""Compare archived pre-fold layers on common comoving slabs. No accuracy verdict."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from typing import NamedTuple


HERE = Path(__file__).resolve().parent
SIDES, CLOCKS = (16, 32), (192, 384)
GAMMA, SOUND = 5/3, .018
MEAN = .16*3/(8*math.pi)
K0 = SOUND**2/(GAMMA*MEAN**(GAMMA-1))
ARCHIVES = {
    "infall": "7718215439d62a7ee25849dfefcfcec568106b02",
    "linear": "a211a392c739f567c58012a912a3280388ab5a8d",
    "spatial": "27553dae41691cc6c7e764b65883f9a9c3df7f43",
}
SHOCK = "0776121bd6e489139f89395bc6ffd87f0fa0e9f3e4ee7b6bad3de6147bb37adc"
PROFILE = "7b627d714c3a895fe85efb86bb1af03603ccb80c702e7893c78f764b6e887a0a"
INFALL = "604b212baa4002eacf62161c66d73694e04410b5214d18c79a6d3027c1083503"
SUM = math.fsum


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(path, digest):
    data = path.read_bytes()
    require(sha256(data).hexdigest() == digest, "changed input "+path.name)
    return data


def close(actual, expected, label, tol=1e-14):
    require(abs(actual-expected) <= tol, label)


class Layer(NamedTuple):
    x: float
    h: float
    mass: float
    pressure: float
    log_k: float
    left: float
    right: float


def project(layers, n):
    """Integrate constant rho, P, log K/K_init and spatially linear q on each intersection."""
    require(n >= 2 and n % 2 == 0 and layers, "slab grid")
    bins = [[] for _ in range(n)]
    for i, u in enumerate(layers):
        require(all(map(math.isfinite, u)) and min(u.h, u.mass, u.pressure) > 0, "positive layers")
        end = layers[i+1].x if i+1 < len(layers) else layers[0].x+1
        close(u.x+u.h, end, "gap or overlap")
        rho = u.mass/u.h
        slope = (u.right-u.left)/u.h
        # Work in the unwrapped chart and reduce only the receiving bin index.
        for j in range(math.floor(u.x*n), math.ceil(end*n)):
            l, r = max(u.x, j/n), min(end, (j+1)/n)
            if r <= l:
                continue
            h = r-l
            ql, qr = u.left+slope*(l-u.x), u.left+slope*(r-u.x)
            bins[j % n].append((h, rho*h, (ql+qr)/2, (qr-ql)**2/12, u))
    rows = []
    for parts in bins:
        close(SUM(t[0] for t in parts), 1/n, "incomplete receiving slab")
        mass = SUM(t[1] for t in parts)
        momentum = SUM(m*q for _, m, q, _, _ in parts)
        mean = momentum/mass
        # The positive variance includes both within-overlap and between-overlap terms.
        variance = SUM(m*((q-mean)**2+v)/2 for _, m, q, v, _ in parts)
        bulk = mass*mean**2/2
        heat = SUM(h*u.pressure/(GAMMA-1) for h, _, _, _, u in parts)
        native = SUM(h*K0*(u.mass/u.h)**GAMMA/(GAMMA-1) for h, _, _, _, u in parts)
        cold = K0*(n*mass)**GAMMA/(n*(GAMMA-1))
        rows.append(dict(mass=mass, rho=n*mass, pressure=n*(GAMMA-1)*heat,
                         log_k=SUM(m*u.log_k for _, m, _, _, u in parts)/mass,
                         momentum=momentum, q=mean, kinetic=bulk+variance, bulk=bulk,
                         unresolved=variance, internal=heat, cold=cold, subslab_cold=native-cold,
                         excess_native=heat-native))
    totals = {k: SUM(r[k] for r in rows) for k in
              ("mass", "momentum", "internal", "kinetic", "bulk", "unresolved", "cold",
               "subslab_cold", "excess_native")}
    totals.update(entropy=SUM(r["mass"]*r["log_k"] for r in rows),
                  momentum_left=SUM(r["momentum"] for r in rows[:n//2]),
                  momentum_right=SUM(r["momentum"] for r in rows[n//2:]))
    independent = dict(mass=SUM(u.mass for u in layers),
                       momentum=SUM(u.mass*(u.left+u.right)/2 for u in layers),
                       entropy=SUM(u.mass*u.log_k for u in layers),
                       internal=SUM(u.pressure*u.h/(GAMMA-1) for u in layers),
                       kinetic=SUM(u.mass*(u.left**2+u.left*u.right+u.right**2)/6 for u in layers))
    for k, expected in independent.items():
        close(totals[k], expected, "nonconservative projection "+k)
    return dict(slabs=rows, totals=totals)


def difference(moving, fixed):
    """Signed material minus fixed. Report heat and velocity variance separately."""
    a, b = moving["slabs"], fixed["slabs"]
    require(len(a) == len(b) > 0, "unmatched slabs")
    delta = [{k: x[k]-y[k] for k in x} for x, y in zip(a, b)]
    weights = [x["mass"]+y["mass"] for x, y in zip(a, b)]
    absolute = {k: SUM(abs(d[k]) for d in delta) for k in ("mass", "momentum", "internal")}
    norms = dict(density_l1=absolute["mass"]/MEAN,
                 pressure_l1=absolute["internal"]/fixed["totals"]["internal"],
                 momentum_l1=absolute["momentum"]/(MEAN*SOUND),
                 log_k_l1=SUM(w*abs(d["log_k"]) for w, d in zip(weights, delta))/SUM(weights),
                 max_abs={k: max(abs(d[k]) for d in delta) for k in delta[0]})
    totals = {k: v-fixed["totals"][k] for k, v in moving["totals"].items()}
    close(totals["internal"], SUM(totals[k] for k in ("cold", "subslab_cold", "excess_native")),
          "internal energy split")
    close(totals["kinetic"], totals["bulk"]+totals["unresolved"], "kinetic energy split")
    return dict(slabs=delta, totals=totals, norms=norms)


def particles(x, q):
    n = len(x)
    require(n == len(q) and n >= 4 and n % 2 == 0 and all(map(math.isfinite, x+q)), "DM profile")
    gap = [r-l for l, r in zip(x, x[1:]+[x[0]+1])]
    require(min(gap) > 0, "unordered pre-fold DM")
    return dict(x=x, q=q, spacing=gap, minimum_spacing=min(gap),
                central_label_gap=x[n//2+1]-x[n//2-1])


def particle_delta(a, b):
    require(len(a["x"]) == len(b["x"]), "DM sampling")
    delta = {k: [u-v for u, v in zip(a[k], b[k])] for k in ("x", "q", "spacing")}
    return dict(**delta, rms={k: math.sqrt(SUM(d*d for d in v)/len(v)) for k, v in delta.items()},
                minimum_spacing=a["minimum_spacing"]-b["minimum_spacing"],
                central_label_gap=a["central_label_gap"]-b["central_label_gap"])


def verify_receipt(case, job, count):
    require(case["passed"] is True and case["steps"] == count and case["boundaries"] == count+1
            and all(case[k] == job[k] for k in ("archived_sha256", "output_sha256")),
            "unverified material history")


def endpoints(p, raw, n, clock, end, case):
    """Recheck the two boundaries. The verified stream digest covers the intervening steps."""
    m, count = p.m, end*clock//192
    lines = raw.decode("ascii").splitlines()
    reader = m.Reader("\n".join(lines[:3*n+2]))
    m.check(reader.row(f"MATERIAL_V1 {n} {clock} {count}", 3), (m.EPS, GAMMA, K0), "model")
    labels = [reader.row(f"INITIAL {i}", 6) for i in range(n)]
    start = reader.state(0, n)
    m.initial(labels, start)
    require(lines[-1] == f"END {count}", "material trailer")
    final = m.Reader("\n".join(lines[-(2*n+2):-1])).state(count, n)
    for name, state, a in (("initial", start, .25), ("final", final, .25*2.5**(end/192))):
        close(state.a, a, "material epoch")
        actual = p.measure(state, start)
        require(actual["physical_pass"] and actual["isentropic"] and actual.keys() == case[name].keys(),
                "invalid material endpoint")
        for k, v in actual.items():
            saved = case[name][k]
            if isinstance(v, float):
                close(v, saved, "stale material "+name+" "+k, 1e-11)
            else:
                require(type(v) is type(saved) and v == saved, "stale material verdict or index")
    require(p.support(final.gas) == case["support16"], "stale material restriction")
    return start, final, labels


def material_archive(directory, through):
    import precursor as p
    stages = [e for e in p.ENDS if e <= through]
    require(stages in ([1, 48], [1, 48, 98]) and p.CLOCKS == CLOCKS and p.m.SIDES == (*SIDES, 64),
            "material stages")
    report_raw = (HERE/f"through-{through}.json").read_bytes()
    report = json.loads(report_raw)
    meta = json.loads((directory/"provenance.json").read_bytes())
    original = json.loads(pinned(p.ORIGINAL/"provenance.json", p.MANIFEST))
    pinned(Path(p.m.__file__), p.READER)
    binary = meta["binaries"]["sheet-force"]
    expected = {p.key(n, c, e) for n in p.m.SIDES for c in CLOCKS for e in stages}
    require(report["through"] == through and report["passed"] is True and report["binary"] == binary
            and report["revision"] == meta["revision"] and report["original_manifest"] == p.MANIFEST
            and report["original_reader"] == p.READER and report["cases"].keys() == expected,
            "unverified precursor release")
    states, hashes = {}, {}
    for n in p.m.SIDES:
        for clock in CLOCKS:
            original_hash = original["runs"][f"n{n}-{clock}"]["output_sha256"]
            previous = None
            for e in stages:
                name = p.key(n, clock, e)
                case, job = report["cases"][name], meta["runs"][name]
                verify_receipt(case, job, e*clock//192)
                raw = p.packet((directory/(name+".txt.gz")).read_bytes(), job, binary, n, clock, e)
                hashes[name] = case["output_sha256"]
                require(original_hash == case["original_sha256"], "changed original digest")
                if e == 1:
                    require(original_hash == hashes[name], "short replay differs")
                else:
                    require(case["prefix_through"] == earlier and
                            case["prefix_sha256"] == p.prefix(previous, raw, n, clock, earlier, e),
                            "stale trajectory prefix")
                previous, earlier = raw, e
                start, final, labels = endpoints(p, raw, n, clock, e, case)
                if n in SIDES and e != 1:
                    states[n, clock, 0] = (start, labels)
                    states[n, clock, e] = (final, labels)
    return states, dict(binary=binary, revision=report["revision"], output_sha256=hashes,
                        report_sha256=sha256(report_raw).hexdigest(), precursor_passed=report["passed"])


def fixed_archive():
    """Replay the accepted old samples, keeping the published failures and jump screen."""
    root = HERE.parents[1]
    reference = root.parents[2]/"tests/reference/c2_coupled_box"
    history = json.loads(pinned(root/"shock-profile/results.json", SHOCK))
    pinned(root/"shock-profile/profile_replay.py", PROFILE)
    pinned(root/"slurm/infall.py", INFALL)
    sys.path[:0] = [str(root/"shock-profile"), str(root/"slurm")]
    import profile_replay as old
    import infall
    require(Path(old.__file__).resolve() == root/"shock-profile/profile_replay.py"
            and Path(infall.__file__).resolve() == root/"slurm/infall.py", "wrong historical reader")
    selected = {}
    for study, revision in ARCHIVES.items():
        data = pinned(reference/revision[:10]/(study+".json.gz"), history["archives"][study])
        packet = json.loads(gzip.decompress(data))
        keys = ("drift", "linear") if study == "spatial" else ("8", "16")
        require(packet["source"] == revision and
                packet["cases"].keys() == {f"{k}-{c}" for k in keys for c in CLOCKS}, "fixed inventory")
        for key, case in packet["cases"].items():
            first, count = key.split("-")
            if first == "8":
                continue
            n, clock = (32 if study == "spatial" else 16), int(count)
            policy = first if n == 32 else ("drift" if study == "infall" else "linear")
            name = f"{policy}-{n}-{clock}"
            published = history["cases"][name]
            csv = case["csv"]
            hashes = {part: sha256(csv[part].encode()).hexdigest() for part in ("stop", "finish")}
            require(all(h == case["phases"][k][k+"_csv"] for k, h in hashes.items()), "CSV segment")
            rows = infall.rows_of(infall.join(csv["stop"], csv["finish"]))
            require(len(rows) == clock+1 and published["complete"], "incomplete fixed history")
            start = old.cells(rows[0], n)
            require(all(abs(u.k/K0-1) < 1e-10 for u in start), "fixed initial entropy")
            frames, stats = {}, []
            for j, r in enumerate(rows):
                require(r["step"] == j and all(map(math.isfinite, r.values())) and
                        min(r["min_p"], r["min_rho"]) > 0, "fixed row")
                close(r["a"], .25*2.5**(j/clock), "fixed epoch")
                close(r["tau"], 2*(2-1/math.sqrt(r["a"])), "fixed clock", 1e-13)
                gas = old.cells(r, n)
                stats.append(old.statistics(gas, start))
                if j in (0, clock//4, 98*clock//192):
                    frames[j*192//clock] = (r, gas, stats[-1])
            pre, _, reversal = old.timing(rows, n)
            require(pre == 98*clock//192 and published["original_entropy_loss"] is True,
                    "historical fold or entropy flag")
            close(reversal, published["reversal_a"], "historical reversal", 1e-10)
            for k in ("minimum_k", "thermal_ratio"):
                saved = published["minimum_k" if k == "minimum_k" else "minimum_thermal_ratio"]
                close(min(s[k] for s in stats), saved, "historical minimum "+k, 1e-10)
            for j, label in ((pre, "pre_fold"), (clock, "last_accepted")):
                for k, v in dict(stats[j], a=rows[j]["a"], step=j).items():
                    close(v, published[label][k], "historical "+label+" "+k, 1e-10)
            selected[name] = (n, clock, frames, hashes)
    require(len(selected) == 8 and len(history["cases"]) == 12, "matched sample")
    return selected, dict(archives=history["archives"], report_sha256=SHOCK, cases=history["cases"])


def snapshot(n, state, labels, frame, start):
    row, gas, stats = frame
    close(state.a, row["a"], "unmatched scale factors")
    fixed = project([Layer(i/n, 1/n, u.rho/n, u.p, math.log(u.k/r.k), u.v, u.v)
                     for i, (u, r) in enumerate(zip(gas, start))], n)
    moving = project([Layer(u.x, u.h, u.m, u.p, math.log(u.p/(K0*(u.m/u.h)**GAMMA)),
                            u.q, state.gas[(i+1) % n].q) for i, u in enumerate(state.gas)], n)
    for k, v in (("internal", state.internal), ("kinetic", state.gas_ke)):
        close(moving["totals"][k], v, "reported material "+k)
    f = fixed["totals"]
    close(f["entropy"]/f["mass"], stats["mean_log_k"], "fixed log K", 1e-10)
    close(f["internal"]+f["kinetic"], row["gas_energy"], "fixed gas energy", 1e-11)
    dm = particles([u.x for u in state.dm], [u.q for u in state.dm])
    ref = particles([row[f"dm_x_{i}"] for i in range(n)], [row[f"dm_q_{i}"] for i in range(n)])
    close(row["dm_mass"]*SUM(q*q for q in ref["q"])/(2*n), row["dm_kinetic"], "fixed DM energy", 1e-11)
    if row["step"] == 0:
        for i, (u, v) in enumerate(zip(moving["slabs"], fixed["slabs"])):
            close(u["mass"], v["mass"], "initial mass")
            close(u["pressure"], v["pressure"], "initial pressure")
            close(v["q"], labels[i][2], "initial fixed q", 1e-10)
            close(u["q"], labels[i][3], "initial material q", 1e-10)
            for k in ("x", "q"):
                close(dm[k][i], ref[k][i], "initial DM "+k, 1e-10)
    return dict(a=state.a, step=int(row["step"]), material=moving, fixed=fixed, fixed_statistics=stats,
                difference=difference(moving, fixed),
                dm=dict(material=dm, fixed=ref, difference=particle_delta(dm, ref)))


def review(directory, through):
    require(through in (48, 98), "unsupported endpoint")
    material, source = material_archive(directory, through)
    old, historical = fixed_archive()
    cases = {}
    for name, (n, clock, frames, hashes) in old.items():
        samples = {e: snapshot(n, *material[n, clock, e], frame, frames[0][1])
                   for e, frame in frames.items() if e <= through}
        require(samples.keys() == ({0, 48} if through == 48 else {0, 48, 98}), "epoch inventory")
        cases[name] = dict(n=n, clock=clock, csv_sha256=hashes, samples=samples)
    return dict(through=through, cases=cases, historical=historical, material=source,
                units=dict(x="comoving [0,1), slab i spans [i/N,(i+1)/N), transverse area 1",
                           rho="a^3 rho_phys", pressure="a^5 P_phys", q="a v_pec,x",
                           momentum="integral rho q dx", log_k="mass-weighted log K/K_initial in c_v",
                           energy="integrated supercomoving gas energy per slab",
                           density_l1="mean gas density", pressure_l1="fixed integrated pressure",
                           momentum_l1="gas mass times 0.018"),
                model=dict(gamma=GAMMA, sound=SOUND, mean_density=MEAN, K0=K0, epsilon=1/16,
                           material="linear face q, isentropic material layers",
                           fixed="unpaired fixed-volume Drift or limited-linear, label-integrated initial q",
                           difference="material minus fixed, diagnostic only"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=(48, 98), type=int, required=True)
    args = parser.parse_args()
    print(json.dumps(review(args.rows, args.through), sort_keys=True, indent=2, allow_nan=False))
