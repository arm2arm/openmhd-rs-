#!/usr/bin/env python3
"""Reconstruct the homogeneous EdS gas, particle and guide-field accounts."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys

N, COUNT, STEPS = 8, 512, 32
START, END, GAMMA = .25, 5/16, 5/3
MASS = 3/(8*math.pi)
GAS, DM = .16*MASS, .84*MASS
PRESSURE, GUIDE = GAS*.12**2/GAMMA, math.sqrt(GAS)/4
SCALES = {"zero": 0., "guide": GUIDE}
LIMIT, BUDGET, CLOCK = 1e-10, 1e-12, 1e-13
DIGEST = re.compile("[0-9a-f]{64}")
FIELDS = {
    "ROW": ("a tau gas_mass dm_mass px py pz fx fy fz max_speed max_acc rho_min rho_max "
            "p_min p_max gas_E dm_T mesh_pair mesh_self tree pair_error bx by bz b_error "
            "div_ls div_face div_limited W_B W_G"),
    "STEP": ("before dt after mid cfl B0 B1 WB0 WB1 gas_kick dm_kick kick_error face_mass "
             "face_error face_work pressure_error flux_error"),
    "GAS": "x y z volume m jx jy jz E Ax Ay Az phi Bx By Bz gx gy gz potential",
    "DM": "x y z m qx qy qz gx gy gz potential",
}
DIV = ("div_ls", "div_face", "div_limited")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def clock(i):
    a = START*(END/START)**(i/STEPS)
    return a, 2*(1/math.sqrt(START)-1/math.sqrt(a))


def factors(a, b):
    r = (a*b)**.25
    drift = 2*(1/math.sqrt(a)-1/math.sqrt(b))
    mid = (2/(1/math.sqrt(a)+1/math.sqrt(b)))**2
    return dict(before=2*(r-math.sqrt(a)), dt=drift, after=2*(math.sqrt(b)-r), mid=mid)


def read(stream, tag, i):
    items = next(stream, "").split()
    keys = FIELDS[tag].split()
    require(len(items) == len(keys)+2 and items[:2] == [tag, str(i)], f"expected {tag} {i}")
    values = list(map(float, items[2:]))
    require(all(map(math.isfinite, values)), f"nonfinite {tag} {i}")
    return dict(zip(keys, values))


def vector(r, prefix=""):
    return tuple(r[prefix+k] for k in "xyz")


def site(i, gas):
    return tuple((i//stride % N + (.5 if gas else 0))/N for stride in (1, N, N*N))


def divergences(field):
    """Return max |h div B| for the three stencils on the periodic cubic mesh."""
    require(len(field) == COUNT, "field size")
    # Linear one-ring fits on cubes are centred differences. Store their
    # dimensionless gradients and limit each component on all six faces.
    def neighbour(i, stride, direction):
        x = i//stride % N
        return i+stride*((x+direction) % N-x)

    adjacent = [[(neighbour(i, s, -1), neighbour(i, s, 1)) for s in (1, N, N*N)]
                for i in range(COUNT)]
    slopes = []
    trace = arithmetic = limited = 0.
    for i, pairs in enumerate(adjacent):
        diag, clipped = [], []
        for k, value in enumerate(field[i]):
            gradient = [(field[r][k]-field[l][k])/2 for l, r in pairs]
            stencil = [value]+[field[j][k] for pair in pairs for j in pair]
            room = min(max(stencil)-value, value-min(stencil))
            peak = max(map(abs, gradient))/2
            diag.append(gradient[k])
            clipped.append(gradient[k]*min(1., room/peak) if peak else 0.)
        trace = max(trace, abs(math.fsum(diag)))
        slopes.append(clipped)
    for i, pairs in enumerate(adjacent):
        mean, linear = [], []
        for k, (l, r) in enumerate(pairs):
            left = (field[i][k]+field[l][k])/2
            right = (field[i][k]+field[r][k])/2
            mean.append(right-left)
            left += (slopes[l][k]-slopes[i][k])/4
            right += (slopes[i][k]-slopes[r][k])/4
            linear.append(right-left)
        arithmetic = max(arithmetic, abs(math.fsum(mean)))
        limited = max(limited, abs(math.fsum(linear)))
    return dict(zip(DIV, (trace, arithmetic, limited)))


class Audit:
    """Keep distinct physical failures and the largest error of each kind."""
    def __init__(self):
        self.peak, self.failed = {}, []

    def check(self, i, key, error, limit=LIMIT):
        value = abs(error)
        require(math.isfinite(value), "invalid derived "+key)
        if key not in self.peak or self.peak[key]["error"] < value:
            self.peak[key] = dict(step=i, error=value, limit=limit)
        if value > limit:
            self.failed.append(dict(step=i, check=key, error=value, limit=limit))


def endpoint(audit, i, row, gas, dm, guide):
    """Recover every cell pressure and both species' global sums independently."""
    a = clock(i)[0]
    require(len(gas) == len(dm) == COUNT, "endpoint inventory")
    require(all(c["m"] > 0 and c["volume"] > 0 for c in gas)
            and all(c["m"] > 0 for c in dm), "nonpositive mass or volume")
    for group, cells, mass in (("gas", gas, GAS), ("dm", dm, DM)):
        offsets = [math.dist([math.remainder(x-y, 1.) for x, y in
                              zip(vector(c), site(j, group == "gas"))], (0., 0., 0.))
                   for j, c in enumerate(cells)]
        audit.check(i, group+"_site", max(offsets))
        audit.check(i, group+"_owner_mass", max(abs(c["m"]*COUNT/mass-1) for c in cells))
    audit.check(i, "cell_volume", max(abs(c["volume"]*COUNT-1) for c in gas))
    rho = [c["m"]/c["volume"] for c in gas]
    b = [tuple(x/math.sqrt(a) for x in vector(c, "B")) for c in gas]
    p = [(GAMMA-1)*((c["E"]-.5*math.hypot(*vector(c, "j"))**2/c["m"])/c["volume"]
                    -.5*math.hypot(*vector(c, "B"))**2) for c in gas]
    audit.check(i, "cell_density", max(abs(x/GAS-1) for x in rho))
    audit.check(i, "cell_pressure", max(abs(x/PRESSURE-1) for x in p))
    error = max(math.dist(v, (0., guide, 0.)) for v in b)
    audit.check(i, "cell_field", error/GUIDE)
    divergence = divergences(b)
    for key, value in divergence.items():
        audit.check(i, "cell_"+key, value/GUIDE)
    both = gas+dm
    speed = max([math.hypot(*vector(c, "j"))/c["m"] for c in gas]
                + [math.hypot(*vector(c, "q")) for c in dm])
    accel = max(math.hypot(*vector(c, "g")) for c in both)
    audit.check(i, "owner_speed", speed)
    audit.check(i, "owner_acceleration", accel)
    u = .5*math.fsum(c["m"]*c["potential"] for c in both)
    pair_error = u-row["mesh_pair"]-row["tree"]
    audit.check(i, "endpoint_pair", pair_error, BUDGET)
    recovered = dict(gas_mass=math.fsum(c["m"] for c in gas), dm_mass=math.fsum(c["m"] for c in dm),
                     gas_E=math.fsum(c["E"] for c in gas),
                     dm_T=.5*math.fsum(c["m"]*math.hypot(*vector(c, "q"))**2 for c in dm),
                     max_speed=speed, max_acc=accel, rho_min=min(rho), rho_max=max(rho),
                     p_min=min(p), p_max=max(p), b_error=error, pair_error=pair_error, **divergence)
    for d, k in enumerate("xyz"):
        recovered["p"+k] = (math.fsum(c["j"+k] for c in gas)
                            + math.fsum(c["m"]*c["q"+k] for c in dm))
        recovered["f"+k] = math.fsum(c["m"]*c["g"+k] for c in both)
        recovered["b"+k] = math.fsum(c["volume"]*v[d] for c, v in zip(gas, b))
    for key, value in recovered.items():
        audit.check(i, "replay_"+key, value-row[key], BUDGET)
    return dict(recovered=recovered, half_mass_potential=u,
                max_A_star=max(math.hypot(*vector(c, "A")) for c in gas),
                max_abs_phi_star=max(abs(c["phi"]) for c in gas))


def boundary(audit, i, r, guide):
    a, tau = clock(i)
    audit.check(i, "a", r["a"]-a, CLOCK)
    audit.check(i, "tau", r["tau"]-tau, CLOCK)
    require(r["rho_min"] <= r["rho_max"] and r["p_min"] <= r["p_max"]
            and all(r[k] >= 0 for k in ("max_speed", "max_acc", "b_error", *DIV)),
            f"invalid extrema at {i}")
    for k, expected in (("gas_mass", GAS), ("dm_mass", DM), ("rho_min", GAS), ("rho_max", GAS),
                        ("p_min", PRESSURE), ("p_max", PRESSURE)):
        audit.check(i, k, r[k]/expected-1)
    audit.check(i, "mean_Bc", math.dist(vector(r, "b"), (0., guide, 0.))/GUIDE)
    for k in ("b_error", *DIV):
        audit.check(i, k, r[k]/GUIDE)
    for k in ("max_speed", "max_acc"):
        audit.check(i, k, r[k])
    audit.check(i, "momentum", math.hypot(*vector(r, "p")))
    audit.check(i, "force", math.hypot(*vector(r, "f")))
    audit.check(i, "gas_energy", r["gas_E"]-(PRESSURE/(GAMMA-1)+a*guide**2/2), BUDGET)
    for k in ("dm_T", "pair_error", "W_G"):
        audit.check(i, k, r[k], BUDGET)
    work = (a-START)*guide**2/2
    audit.check(i, "magnetic_work", r["W_B"]-work, BUDGET)
    if work:
        audit.check(i, "relative_magnetic_work", r["W_B"]/work-1)


def budget(audit, i, old, r, step, guide, cumulative):
    a, b = clock(i-1)[0], clock(i)[0]
    exact = factors(a, b)
    for k, value in exact.items():
        audit.check(i, k, step[k]-value, CLOCK)
    audit.check(i, "cfl", int(not 0 < step["cfl"] <= 1), 0)
    require(all(step[k] >= 0 for k in ("B0", "B1", "kick_error", "face_mass", "face_error",
                                       "pressure_error", "flux_error")), f"invalid magnitude at {i}")
    audit.check(i, "source_pressure", step["pressure_error"])
    audit.check(i, "source_flux", step["flux_error"]/GUIDE)
    mid = exact["mid"]
    source_errors = {}
    for side, width in enumerate((mid-a, b-mid)):
        integral = step[f"B{side}"]
        audit.check(i, f"source_integral_{side}", integral-guide**2/2, BUDGET)
        expected = width*integral
        err = step[f"WB{side}"]-expected
        source_errors[f"source_work_{side}"] = err
        if expected:
            audit.check(i, f"relative_source_work_{side}", err/expected)
    wb, wg = step["WB0"]+step["WB1"], step["gas_kick"]+step["dm_kick"]
    du = r["mesh_pair"]+r["tree"]-(old["mesh_pair"]+old["tree"])
    deg, dkd = r["gas_E"]-old["gas_E"], r["dm_T"]-old["dm_T"]
    # Δ(aU) − mean(U) Δa = mean(a) ΔU. The diagonal is already
    # excluded from mesh_pair. No kinetic work is subtracted here.
    defect = deg+dkd+(a+b)*du/2-wb
    changes = {k: step[k] for k in ("kick_error", "face_error", "face_work", "gas_kick", "dm_kick")}
    changes.update(**source_errors, defect=defect, gas_closure=deg-wb-step["gas_kick"],
                   dm_closure=dkd-step["dm_kick"], energy_closure=deg+dkd-wb-wg,
                   magnetic_ledger=r["W_B"]-old["W_B"]-wb,
                   gravity_ledger=r["W_G"]-old["W_G"]-wg)
    for key, value in changes.items():
        cumulative[key] = cumulative.get(key, 0.)+value
        audit.check(i, key, value, BUDGET)
        audit.check(i, "cumulative_"+key, cumulative[key], BUDGET)
    return changes


def history(raw, name):
    require(b"\r" not in raw and raw.endswith(b"\n"), "expected LF-delimited records")
    stream = iter(raw.decode("ascii").splitlines())
    header = next(stream, "").split()
    guide = SCALES[name]
    require(len(header) == 6 and header[:5] == ["EXPANDING_GUIDE_V1", name, "8", "32", "32"]
            and float(header[-1]) == guide, "wrong case or guide")
    audit = Audit()
    endpoints, checkpoints, cumulative, intervals = {}, [], {}, []
    for i in range(STEPS+1):
        if i:
            step = read(stream, "STEP", i)
        row = read(stream, "ROW", i)
        boundary(audit, i, row, guide)
        if i:
            changes = budget(audit, i, previous, row, step, guide, cumulative)
            intervals.append(dict(step=i, face_mass=step["face_mass"], cfl=step["cfl"],
                                  W_B=row["W_B"], W_G=row["W_G"], **changes))
        if i in (0, STEPS):
            require(next(stream, "").split() == ["CELLS", str(COUNT)], "cell inventory")
            gas = [read(stream, "GAS", j) for j in range(COUNT)]
            dm = [read(stream, "DM", j) for j in range(COUNT)]
            endpoints[i] = endpoint(audit, i, row, gas, dm, guide)
            endpoints[i]["row"] = row
        if i >= STEPS//2:
            fields = next(stream, "").split()
            require(len(fields) == 4 and fields[:2] == ["RESTART", str(i)]
                    and all(DIGEST.fullmatch(k) for k in fields[2:]), f"restart {i}")
            audit.check(i, "restart_mismatch", int(fields[2] != fields[3]), 0)
            checkpoints.append(dict(step=i, original=fields[2], restored=fields[3]))
        previous = row
    require(next(stream, "").split() == ["END", str(STEPS)] and next(stream, None) is None,
            "missing END or trailing data")
    require(len({x["original"] for x in checkpoints}) == len(checkpoints), "repeated epoch digest")
    initial, final = (endpoints[i]["recovered"] for i in (0, STEPS))
    # Ratios derived from measured endpoints, including pressure from conserved energy.
    physical = {}
    for k, n in (("rho_min", 3), ("rho_max", 3), ("p_min", 5), ("p_max", 5), ("by", 2)):
        if k == "by" and not guide:
            continue
        physical[k] = (final[k]/initial[k]*(START/END)**n) if initial[k] else None
    return dict(passed=not audit.failed, failed=audit.failed, maxima=audit.peak, endpoints=endpoints,
                physical_ratios=physical, checkpoints=checkpoints, cumulative=cumulative,
                total_absolute_face_mass=math.fsum(x["face_mass"] for x in intervals),
                absolute_sums={k: math.fsum(abs(x[k]) for x in intervals) for k in cumulative},
                intervals=intervals)


def unique(pairs):
    data = dict(pairs)
    require(len(data) == len(pairs), "duplicate receipt key")
    return data


def receipt(directory, name, job, binary):
    lfs = job["trailing_lfs_removed"]
    require(job["args"] == ["./solver", name, "32"] and job["inputs"] == {"solver": binary}
            and job["cpu"] == job["threads"] == 1 and job["memory"] == "2Gi"
            and job["return_code"] == 0 and job.get("compression") is None
            and type(lfs) is int and lfs in (0, 1), "command or resource request "+name)
    arch, cores, _, memory = job["resources"]
    require((arch, cores, memory) == ("x86_64", "1", "2147483648"), "observed resources "+name)
    raw = (directory/(name+".txt")).read_bytes()
    require(sha256(raw).hexdigest() == job["archived_sha256"]
            and sha256(raw+b"\n"*lfs).hexdigest() == job["output_sha256"], "output hash "+name)
    return raw


def review(directory):
    manifest = json.loads((directory/"provenance.json").read_bytes(), object_pairs_hook=unique)
    binary = manifest["binaries"]["expanding-guide"]
    require(DIGEST.fullmatch(binary) and re.fullmatch("[a-f0-9]{40}", manifest["revision"])
            and manifest["profile"] == "release" and manifest["lto"] == "off"
            and manifest["codegen_units"] == 16, "build identity")
    runs = manifest["runs"]
    physical = {k for k, run in runs.items() if run["inputs"].get("solver") == binary
                or run["args"][:2] in (["./solver", "zero"], ["./solver", "guide"])}
    require(physical == SCALES.keys(), "physical inventory")
    cases = {}
    for name in SCALES:
        run = runs[name]
        result = history(receipt(directory, name, run, binary), name)
        cases[name] = dict(result, output_sha256=run["output_sha256"],
                           archived_sha256=run["archived_sha256"], resources=run["resources"])
    return dict(revision=manifest["revision"], binary=binary, cases=cases,
                passed=all(c["passed"] for c in cases.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    try:
        result = review(parser.parse_args().rows)
        print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, IndexError, KeyError, ArithmeticError, AttributeError) as exc:
        parser.exit(2, f"invalid joint expansion record: {exc}\n")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
