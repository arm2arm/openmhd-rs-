#!/usr/bin/env python3
"""Replay a smooth, ordered material sheet up to a specified pre-fold epoch."""
import argparse
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parent
if (HERE.parent/"material.py").is_file():
    sys.path.insert(0, str(HERE.parent))
import material as m
from material import check, require


ENDS = (1, 48, 98)
CLOCKS = (192, 384)
ORIGINAL = HERE.parent/"rows"
MANIFEST = "2b289797c1357df2d74b23345d07ea1fc056bf5d314d1c16decfc1289d91c38e"
READER = "f75d8be669ea529dca8a99b6c43dfd016fe1c17898cb21c48bf7e742a0fa68ee"


def key(n, clock, end):
    return f"{'material' if end == 1 else 'precursor'}-{n}-{clock}-{end}"


def packet(packed, job, binary, n, clock, end):
    require(n in m.SIDES and clock in CLOCKS and end in ENDS, "unregistered run")
    args = (["./solver", "material", str(n), str(clock)] if end == 1 else
            ["timeout", "1800", "./solver", "precursor", str(n), str(clock), str(end)])
    lfs = job["trailing_lfs_removed"]
    require(job["return_code"] == 0 and job["inputs"] == {"solver": binary}
            and job["args"] == args and job["threads"] == job["cpu"] == 1
            and job["memory"] == "2Gi" and job["compression"] == "gzip"
            and lfs in (0, 1) and sha256(packed).hexdigest() == job["archived_sha256"],
            "receipt "+key(n, clock, end))
    raw = gzip.decompress(packed)+b"\n"*lfs
    require(sha256(raw).hexdigest() == job["output_sha256"], "stdout digest")
    return raw


def prefix(short, long, n, clock, earlier, later):
    """The count field and the final END line are the only exceptions."""
    def split(raw, end):
        count = end*clock//192
        head, sep, body = raw.partition(b"\n")
        tag = f"MATERIAL_V1 {n} {clock} {count} ".encode()
        trailer = f"END {count}\n".encode()
        require(sep and head.startswith(tag) and body.endswith(trailer)
                and b"\r" not in raw, "trajectory framing")
        return head[len(tag):], body[:-len(trailer)]

    a, first = split(short, earlier)
    b, following = split(long, later)
    next_step = f"STEP {earlier*clock//192+1} ".encode()
    require(earlier < later and a == b and first.endswith(b"\n")
            and following.startswith(first+next_step), "changed trajectory prefix")
    return sha256(first).hexdigest()


def adiabat(gas, thermal_ratio):
    """Use masses and widths, not the reported cell entropy, for both signs."""
    ratios = [u.p/(m.K0*(u.m/u.h)**m.GAMMA) for u in gas]
    require(min(ratios) > 0 and all(map(math.isfinite, ratios)), "entropy domain")
    mass = math.fsum(u.m for u in gas)
    entropy = math.fsum(u.m*math.log(k) for u, k in zip(gas, ratios))/(m.GAMMA-1)
    worst = max(abs(k-1) for k in ratios)
    return dict(min_k=min(ratios), max_k=max(ratios), max_abs_k_error=worst,
                entropy_integral=entropy, mass_weighted_k=math.fsum(u.m*k for u, k in zip(gas, ratios))/mass,
                thermal_ratio=thermal_ratio, thermal_error=abs(thermal_ratio-1),
                isentropic=max(worst, abs(thermal_ratio-1)) <= 1e-10)


def compression(state):
    """Central pair spans the two layers that originally shared the x=1/2 face."""
    gas, n = state.gas, len(state.gas)
    h = m.widths([u.x for u in gas])
    spacing = m.widths([p.x for p in state.dm])
    require(n == len(spacing) and n % 2 == 0 and min(h+spacing) > 0, "layer order")
    check(h, [u.h for u in gas], "gas spacing")
    rho = [u.m/w for u, w in zip(gas, h)]
    jump = [max(0., u.q-gas[(i+1) % n].q) for i, u in enumerate(gas)]
    sound = [math.sqrt(m.GAMMA*u.p/r) for u, r in zip(gas, rho)]
    ratio = [dq/c for dq, c in zip(jump, sound)]
    strain = [dq/w for dq, w in zip(jump, h)]
    l, r = n//2-1, n//2
    width = h[l]+h[r]
    return dict(central_density=(gas[l].m+gas[r].m)/width,
                central_pressure=(gas[l].p*h[l]+gas[r].p*h[r])/width,
                central_width_left=h[l], central_width_right=h[r], central_width=width,
                dm_min_spacing=min(spacing), dm_min_i=spacing.index(min(spacing)),
                gas_min_width=min(h), gas_min_i=h.index(min(h)),
                max_jump_over_sound=max(ratio), jump_i=ratio.index(max(ratio)),
                max_compression_rate=max(strain), rate_i=strain.index(max(strain)),
                max_density=max(rho), max_pressure=max(u.p for u in gas))


def support(gas):
    """Restrict by matched material faces and integrated masses on 16 intervals."""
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


def difference(first, second):
    """Signed fine minus coarse on the same initial label pairs at the same epoch."""
    check((first["final"]["a"],), (second["final"]["a"],), "different endpoints")
    a, b = first["support16"], second["support16"]
    check(a["mass"], b["mass"], "unmatched material")
    dh = [y-x for x, y in zip(a["width"], b["width"])]
    drho = [y-x for x, y in zip(a["density"], b["density"])]
    for i, d in enumerate(drho):
        mass_term = (b["mass"][i]-a["mass"][i])/b["width"][i]
        width_term = -a["density"][i]*dh[i]/b["width"][i]
        check((d,), (mass_term+width_term,), "density identity")
    peak = max(range(16), key=lambda i: abs(drho[i]))
    return dict(width=dh, density=drho, density_peak_i=peak, density_max_abs=abs(drho[peak]),
                density_mean_abs=math.fsum(map(abs, drho))/16,
                density_rms=math.sqrt(math.fsum(d*d for d in drho)/16))


def measure(state, start):
    boundary = m.boundary(state, start)
    return dict(boundary, **adiabat(state.gas, boundary["thermal_ratio"]), **compression(state))


def summary(states, steps, last):
    """The extrema are cumulative through this endpoint. Preserve signed balances."""
    pick = {}
    groups = {
        "min": ("min_k", "min_pressure", "gas_min_width", "dm_min_spacing", "central_width"),
        "max": ("max_k", "max_density", "max_pressure", "central_density", "central_pressure",
                "max_jump_over_sound", "max_compression_rate", "max_abs_k_error", "thermal_error"),
    }
    location = dict(gas_min_width="gas_min_i", dm_min_spacing="dm_min_i",
                    max_jump_over_sound="jump_i", max_compression_rate="rate_i")
    for direction, fields in groups.items():
        choose = min if direction == "min" else max
        for field in fields:
            j = choose(range(len(states)), key=lambda k: states[k][field])
            item = dict(step=j, value=states[j][field])
            if field in location:
                item["i"] = states[j][location[field]]
            pick[field] = item
    checks = {k: max(abs(s[k]) for s in states) for k in ("momentum", "net_force", "max_field_error")}
    for k in ("iterations", "reported_last_dq", "quadrature_max", "reported_quadrature_max",
              "max_load_error", "drift_max", "impulse_max", "internal_work_max", "pressure_residual",
              "work_chain", "mech_residual", "expansion_residual", "expansion_mismatch"):
        checks[k] = max(abs(s[k]) for s in steps)
    totals = {k: math.fsum(row[k] for row in steps) for k in (
        "binding_change", "kinetic_change", "internal_change", "gravity_work", "pressure_work",
        "pressure_residual", "work_chain", "mech_residual", "expansion_residual",
        "expansion_prediction", "expansion_mismatch")}
    return dict(steps=len(steps), boundaries=len(states), initial=states[0], final=states[-1],
                extrema=pick, max_abs=checks, signed_totals=totals, support16=support(last.gas),
                passed=all(s["physical_pass"] and s["isentropic"] for s in states))


def replay(raw, n, clock, ends):
    # Every earlier native record has already been checked byte-for-byte.
    # Reconstruct each distinct field and both quadratures only once.
    targets = {end*clock//192: end for end in ends}
    count = max(targets)
    stream = m.Reader(raw.decode("ascii"))
    check(stream.row(f"MATERIAL_V1 {n} {clock} {count}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [stream.row(f"INITIAL {i}", 6) for i in range(n)]
    start = old = stream.state(0, n)
    check((start.a,), (m.A0,), "initial epoch")
    m.initial(labels, start)
    states, steps, result = [measure(start, start)], [], {}
    for j in range(1, count+1):
        info = m.Step(*stream.row(f"STEP {j}", 13))
        check(info[:5], m.factors(j, clock), "Einstein-de Sitter integrals")
        loads = [m.Load(*stream.row(f"LOAD {i}", 4)) for i in range(n)]
        new = stream.state(j, n)
        states.append(measure(new, start))
        steps.append(m.advance(old, new, states[-2], states[-1], info, loads))
        if j in targets:
            result[targets[j]] = summary(states, steps, new)
        old = new
    stream.row(f"END {count}", 0)
    require(next(stream.lines, None) is None, "trailing material rows")
    return result


def review(directory, through):
    require(through in ENDS, "endpoint")
    ends = [e for e in ENDS if e <= through]
    original = (ORIGINAL/"provenance.json").read_bytes()
    require(sha256(original).hexdigest() == MANIFEST
            and sha256(Path(m.__file__).read_bytes()).hexdigest() == READER, "changed material input")
    baseline = json.loads(original)
    meta = json.loads((directory/"provenance.json").read_bytes())
    binary, jobs = meta["binaries"]["sheet-force"], meta["runs"]
    require(re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"]), "build")
    legal = {key(n, c, e) for n in m.SIDES for c in CLOCKS for e in ENDS}
    needed = {key(n, c, e) for n in m.SIDES for c in CLOCKS for e in ends}
    captures = {k for k, row in jobs.items() if row["args"][:2] == ["./solver", "material"]
                or "precursor" in row["args"] or re.match(r"(material|precursor)-\d+-", k)}
    require(needed <= captures <= legal, "run inventory")
    cases, grid, time = {}, {}, {}
    for n in m.SIDES:
        for clock in CLOCKS:
            name = f"n{n}-{clock}"
            ref = baseline["runs"][name]
            saved = (ORIGINAL/(name+".txt")).read_bytes()
            m.verified(saved, ref, baseline["binaries"]["sheet-force"], n, clock)
            previous = saved+b"\n"*ref["trailing_lfs_removed"]
            receipts = {}
            for e in ends:
                k = key(n, clock, e)
                job = jobs[k]
                raw = packet((directory/(k+".txt.gz")).read_bytes(), job, binary, n, clock, e)
                receipt = dict(archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"],
                               original_sha256=ref["output_sha256"])
                if e == 1:
                    require(raw == previous, "changed original release "+k)
                else:
                    earlier = ENDS[ENDS.index(e)-1]
                    receipt.update(prefix_through=earlier,
                                   prefix_sha256=prefix(previous, raw, n, clock, earlier, e))
                receipts[e] = receipt
                previous = raw
            for e, case in replay(previous, n, clock, ends).items():
                k = key(n, clock, e)
                cases[k] = dict(case, **receipts[e])
                if n != m.SIDES[0]:
                    grid[k] = difference(cases[key(n//2, clock, e)], case)
                if clock != CLOCKS[0]:
                    time[k] = difference(cases[key(n, clock//2, e)], case)
    require(cases.keys() == needed, "endpoint inventory")
    return dict(through=through, binary=binary, revision=meta["revision"],
                original_manifest=MANIFEST, original_reader=READER, cases=cases,
                grid_changes=grid, clock_changes=time, passed=all(s["passed"] for s in cases.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", choices=ENDS, type=int, required=True)
    args = parser.parse_args()
    report = review(args.rows, args.through)
    print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
    sys.exit(0 if report["passed"] else 1)
