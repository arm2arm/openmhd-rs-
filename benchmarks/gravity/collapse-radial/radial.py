#!/usr/bin/env python3
"""Replay the radial gas ledgers and compare the released profile and shock controls."""
import argparse
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import sys
import zlib

from profiles import compare, require, shock

EPS = ("0.1", "0.05", "0.025")
MATRIX = ((128, 1, 2, 6), (256, 1, 2, 6), (512, 1, 2, 6),
          (512, 2, 2, 6), (512, 1, 3, 6), (512, 1, 2, 7))
LABELS = (0, 20, 50, 75, 80, 85, 100, 125)
TOL = 1e-10


def names(end):
    return {f"radial-{n}-{round(float(e)*1000):03d}-{c}-{r}-{a}-{end}": (n, e, c, r, a, end)
            for e in EPS for n, c, r, a in MATRIX}


def command(args):
    return ["timeout", "1800", "./solver", *map(str, args)]


def digest(body):
    return sha256(body).hexdigest()


def packet(packed, job, binary, args):
    missing = job["trailing_lfs_removed"]
    require(job["args"] == command(args) and job["inputs"] == {"solver": binary}
            and job["compression"] == "gzip" and job["memory"] == "2Gi"
            and job["return_code"] == 0 and job["cpu"] == job["threads"] == 1
            and job["resources"][:2] == ["x86_64", "1"] and job["resources"][-1] == "2147483648"
            and type(missing) is int and missing in (0, 1)
            and digest(packed) == job["archived_sha256"], "radial receipt")
    raw = gzip.decompress(packed)
    require(raw.endswith(b"\n") and digest(raw+b"\n"*missing) == job["output_sha256"],
            "radial native digest")
    return raw


def volume(i, n):
    return (4*math.pi/3)*((i+1)**3-i**3)/n**3


def center(i, n):
    return .75*((i+1)**4-i**4)/(((i+1)**3-i**3)*n)


def shell_int(lo, hi, count):
    """Composite Simpson rule, separate from the solver's Gauss nodes."""
    def sample(i):
        r = lo+(hi-lo)*i/count
        t = min(1., max(0., 8*(1-r)))
        return 4*math.pi*r*r*(10*t**3-15*t**4+6*t**5)/math.sqrt(r*r+.0025)
    return ((hi-lo)/(3*count))*(sample(0)+sample(count)
                               + math.fsum((4 if i % 2 else 2)*sample(i) for i in range(1, count)))


@lru_cache(maxsize=3)
def cloud(n):
    norm = shell_int(0., 1., 16384)
    return [shell_int(i/n, (i+1)/n, 64)/norm for i in range(n)]


def field(target, centers, masses, eps):
    """Differentiate the angular integral (D+ − D−)/(2rs) at fixed source radius."""
    def term(s, m):
        dp = math.sqrt((target+s)**2+eps**2)
        dm = math.sqrt((target-s)**2+eps**2)
        factor = .5*m/(target*s)
        return (-factor*(dp-dm),
                factor*((target+s)/dp - (target-s)/dm - (dp-dm)/target))
    vec = [term(s, m) for s, m in zip(centers, masses)]
    return tuple(map(math.fsum, zip(*vec)))


def numbers(line, prefix, count):
    items = line.split()
    require(items[:len(prefix)] == prefix and len(items) == len(prefix)+count,
            "expected "+" ".join(prefix))
    values = tuple(float(v) for v in items[len(prefix):])
    require(all(map(math.isfinite, values)), "nonfinite value")
    return values


def check_state(n, radius, eps, ambient, label, rows, stats):
    count = radius*n
    require(len(rows) == count and all(q[0] > 0 and q[2] > 0 for q in rows), "shell inventory")
    centers = [center(i, n) for i in range(count)]
    vol = [volume(i, n) for i in range(count)]
    masses = [q[0]*dv for q, dv in zip(rows, vol)]
    thermal = math.fsum(q[2]*dv*1.5 for q, dv in zip(rows, vol))
    kinetic = .5*math.fsum(q[1]**2*m for q, m in zip(rows, masses))
    binding = .5*math.fsum(q[3]*m for q, m in zip(rows, masses))
    mass = math.fsum(masses)
    expected = (mass, thermal+kinetic, binding, min(q[0] for q in rows),
                min(q[2] for q in rows), max(abs(q[1]) for q in rows))
    error = max(abs(a-b) for a, b in zip(stats, expected))
    require(error < TOL, "shell gas or potential ledger")
    if label == 0:
        model = cloud(n)+[0.]*(count-n)
        initial = max(abs(m-ambient*dv-c) for m, dv, c in zip(masses, vol, model))
        require(initial < TOL and abs(mass-1.-4*math.pi*radius**3*ambient/3) < TOL
                and all(v == 0. and abs(1.5*p/rho-.05) < TOL for rho, v, p, _, _ in rows),
                "cloud initialization")
    probes = (0, n//16, n//2, n-1, n, count-1)
    worst = max(abs(x-y) for i in probes
                for x, y in zip(field(centers[i], centers, masses, eps), rows[i][3:]))
    require(worst < TOL, "independent Plummer sum")
    inward = math.fsum(q[1]*m for q, m in zip(rows[:n//2], masses))
    require(label != 20 or inward < 0, "no inward half-radius momentum")
    out = dict(mass=mass, kinetic=kinetic, internal=thermal, binding=binding,
               momentum_inside_half=inward, min_density=expected[3], min_pressure=expected[4],
               peak_speed=expected[5], ledger_error=error, field_error=worst,
               central_density=rows[0][0], central_pressure=rows[0][2])
    if label == 0:
        out["shell_mass_error"] = initial
    return out


def clock_step(values, t, target, clock):
    nxt, dt, old, pred, rho, p = values[:6]
    require(t < nxt <= target and min(dt, old, pred, rho, p) > 0
            and dt == min((.3/clock)*old, target-t) and nxt == t+dt
            and dt <= .5*pred, "radial clock or predictor")
    return nxt


def process(raw, args):
    n, e, clock, radius, exponent, end = args
    eps, ambient = float(e), 10.**(-exponent)
    lines = iter(raw.decode("ascii").splitlines())
    header = numbers(next(lines), ["RADIAL_V1"], 6)
    require(header == (n, eps, .3/clock, radius, ambient, end), "radial header")
    frames, series = {}, {}
    extrema = {}
    t = step = 0
    start = previous = None
    for label in LABELS:
        target = label/100
        while t < target:
            step += 1
            row = numbers(next(lines), ["STEP", str(step)], 12)
            t = clock_step(row, t, target, clock)
            previous = row[6:]
            m, gas, u, rho, p, vmax = previous
            dm = m-start[0]
            de = (gas+u)-(start[1]+start[2])
            require(abs(dm) < TOL and abs(de) < TOL and min(rho, p) > 0 and vmax >= 0,
                    "accepted ledger")
            for key, x in dict(dm=dm, de=de, dt=row[1], predictor_cfl=row[1]/row[3],
                               rho=min(row[4], rho), pressure=min(row[5], p), peak_speed=vmax).items():
                a = extrema.setdefault(key, {})
                for tag, sign in [("min", -1), ("max", 1)]:
                    if tag not in a or sign*x > sign*a[tag]["value"]:
                        a[tag] = dict(value=x, t=t, step=step)
        stats = numbers(next(lines), ["FRAME", str(label), str(step)], 6)
        if label == 0:
            start = stats
        else:
            require(stats == previous, "frame step mismatch")
        rows = [numbers(next(lines), ["SHELL", str(i)], 5) for i in range(n*radius)]
        frames[str(label)] = dict(step=step, **check_state(n, radius, eps, ambient, label, rows, stats))
        series[label] = [row[:3] for row in rows]
        if label == end:
            break
    numbers(next(lines), ["END", str(step)], 0)
    require(next(lines, None) is None, "trailing records")
    result = dict(steps=step, frames=frames, extrema=extrema, passed=True)
    if end == 125:
        result["shock"] = shock({t: series[t] for t in (75, 80, 85)}, n, eps)
    return result, series


def prefix(raw, earlier):
    body = earlier.split(b"\n", 1)[1].rsplit(b"END ", 1)[0]
    require(body and raw.split(b"\n", 1)[1].startswith(body), "changed 0.20 prefix")
    return digest(body)


def compare_cases(left, right, cases, data, end, eps):
    nl, a = data[left]
    nr, b = data[right]
    out = {}
    for label in ([20] if end == 20 else [80, 125]):
        diff = compare(a[label], nl, b[label], nr, float(eps))
        # The complete native shell profiles remain archived. Do not duplicate
        # several copies of identical bins across every paired comparison.
        out[str(label)] = {k: v for k, v in diff.items() if k != "bins"}
    result = dict(left=left, right=right, profiles=out)
    if end == 125:
        x, y = (cases[k]["shock"] for k in (left, right))
        shift = abs(x["radius"]/y["radius"]-1) if x["detected"] and y["detected"] else None
        result.update(front_change=shift,
                      front_ok=shift is not None and shift < .005 and not x["in_core"] and not y["in_core"],
                      profiles_ok=all(prof["regions"][region][k] < .01
                                      for prof in out.values() for region in ("full", "resolved")
                                      for k in ("rho", "u", "vr")))
    return result


def review(directory, end):
    meta = json.loads((directory/"provenance.json").read_bytes())
    binary = meta["binaries"]["collapse-radial"]
    jobs = meta["runs"]
    actual = {k for k, v in jobs.items() if "timeout" in v["args"] or k.startswith("radial-")}
    earlier = names(20)
    expected = names(125)
    require((actual == earlier.keys() | expected.keys() or (end == 20 and actual == earlier.keys()))
            and {p.name for p in directory.glob("radial-*")} == {k+".txt.gz" for k in actual}
            and re.fullmatch("[0-9a-f]{64}", binary) and re.fullmatch("[0-9a-f]{40}", meta["revision"])
            and meta["profile"] == "release" and meta["lto"] == "off" and meta["codegen_units"] == 16,
            "radial inventory")
    before = None
    if end == 125:
        prior = (directory.parent/"through-20.json").read_bytes()
        before = digest(prior)
        require(json.loads(prior) == review(directory, 20), "pilot replay changed")
    cases, data, grid, controls, softening = {}, {}, {}, {}, {}

    def unpack(key, args):
        return packet((directory/(key+".txt.gz")).read_bytes(), jobs[key], binary, args)

    for name, args in names(end).items():
        raw = unpack(name, args)
        result, history = process(raw, args)
        if end == 125:
            short = name.removesuffix("-125")+"-20"
            result["pilot_prefix_sha256"] = prefix(raw, unpack(short, earlier[short]))
        cases[name] = dict(result, native=jobs[name]["output_sha256"], args=list(args))
        data[name] = (args[0], history)
    usable = {}
    for e in EPS:
        group = [k for k, args in names(end).items() if args[1] == e]
        grid[e] = [compare_cases(group[i], group[i+1], cases, data, end, e) for i in [0, 1]]
        controls[e] = {label: compare_cases(k, group[2], cases, data, end, e)
                       for k, label in zip(group[3:], ("step", "domain", "ambient"))}
        if end == 125:
            usable[e] = all(item["front_ok"] and item["profiles_ok"]
                            for item in [grid[e][1], *controls[e].values()])
    for a, b in zip(EPS, EPS[1:]):
        left, right = [grid[x][1]["right"] for x in (a, b)]
        # Use the larger excluded centre and compare at fixed N and clock.
        softening[a+"-to-"+b] = compare_cases(left, right, cases, data, end, a)
    return dict(binary=binary, revision=meta["revision"], through=end, pilot_sha256=before,
                cases=cases, grid=grid, controls=controls, softening=softening,
                usable=usable, engineering_passed=True, passed=all(usable.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rows", type=Path)
    parser.add_argument("--through", type=int, choices=[20, 125], required=True)
    opt = parser.parse_args()
    try:
        report = review(opt.rows, opt.through)
        print(json.dumps(report, indent=2, sort_keys=True, allow_nan=False))
        sys.exit(0 if report["passed"] else 1)
    except (OSError, EOFError, ArithmeticError, ValueError, StopIteration, KeyError, TypeError,
            IndexError, zlib.error) as error:
        parser.exit(2, f"invalid radial archive: {error}\n")
