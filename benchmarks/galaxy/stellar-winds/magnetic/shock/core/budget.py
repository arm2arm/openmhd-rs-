"""Reconstruct the first transport, tracer and entropy budgets of each replay."""
from math import fsum, sqrt
from typing import NamedTuple
import re
import sys

from trial import HERE, require
from convergence import numbers

# Reuse the read-only region and whole-box checks of the guarded ladder.
sys.path.insert(0, str(HERE.parent / "precision"))
from reduce import Moments, parse, load as reference

RHO = 1.8753435076771594
PRESSURE = 1.9369964088639346
SPEED = 1.1424086558357338
ENTROPY = PRESSURE / RHO**(5/3)
FIELD = 0.8


def read(lines, marker, count):
    label, *values = next(lines).split()
    require(label == marker and len(values) == count, marker + " record")
    return values


def hashes(items):
    require(all(re.fullmatch("[0-9a-f]{64}", item) for item in items), "restart digests")


def measure(rows, weight):
    volume = fsum(weight)
    require(volume > 0 and len(weight) == len(rows), "sample weights")
    normalized = [v / volume for v in weight]
    result = {}
    for key in rows[0]:
        terms = [(w, row[key]) for w, row in zip(normalized, rows)]
        result[key] = Moments(fsum(w*x for w, x in terms), fsum(w*abs(x) for w, x in terms),
                              sqrt(fsum(w*x*x for w, x in terms)))
    return result


class Step(NamedTuple):
    time: float
    dt: float
    samples: int
    values: dict
    budget: float
    closure: float


def step(lines, wanted, state=None):
    frozen = read(lines, "FREEZE", 6)
    target, prev, time, outer = numbers(frozen[:4])
    hashes(frozen[4:])
    require(target == wanted and prev < wanted <= time, "checkpoint crossing")
    if state is not None:
        require((outer, time) == (state.steps, state.time), "checkpoint state")
    t, dt, count, offset = numbers(read(lines, "STEP", 4))
    require(t == time and dt > 0 and count > 0 and count.is_integer() and offset > 1, "step")
    require(numbers(read(lines, "OPEN", 1))[0] > 0, "missing opening impulse")
    drift, = numbers(read(lines, "DRIFT", 1))
    cells = {}
    for _ in range(int(count)):
        i, *vals = read(lines, "CELL", 7)
        require(i not in cells, "duplicate core cell")
        cells[i] = numbers(vals)
    mass, initial, opening, seeded, sent, closing, final = numbers(read(lines, "SOURCE", 7))
    passive, = numbers(read(lines, "PASSIVE", 1))
    require(mass > 0, "total mass")
    budget = max(abs(x) for x in (drift, passive, (seeded-initial-opening)/mass, (sent-seeded)/mass,
                                  (final-sent-closing)/mass, (final-initial-opening-closing)/mass))
    require(budget <= 1e-10, "tracer source and transport budget")
    closure, rows, weight = 0., [], []
    for i, (v0, f0, f1, seeded_tracer, _, last) in cells.items():
        j, *parts = read(lines, "PART", 10)
        m0, m1, v1, b0, star, b1, label, k0, k1 = numbers(parts)
        require(i == j and min(m0, m1, v0, v1, k0, k1, label) > 0, "cell identity and positivity")
        u0, u1 = v0/m0, v1/m1
        bmean = 0.5*(b0+star)
        curl = 0.5*(u0+u1)*(star-b0)/FIELD
        exchange = bmean*0.5*(v0+v1)*(1/m1-1/m0)/FIELD
        volume = bmean*0.5*(1/m0+1/m1)*(v1-v0)/FIELD
        damping = u1*(b1-star)/FIELD
        delta = f1-f0
        closure = max(closure, abs(f0-u0*b0/FIELD), abs(f1-u1*b1/FIELD),
                      abs(delta-curl-exchange-volume-damping))
        passive_change = label-offset-f0
        tracer = seeded_tracer + 0.5*dt*last-f0
        rows.append(dict(curl=curl, exchange=exchange, volume=volume, density=exchange+volume,
                         damping=damping, delta=delta, passive=passive_change,
                         stretch=tracer-passive_change, tracer=tracer, residual=delta-tracer,
                         before=f0-1, after=f1-1, growth=abs(f1-1)-abs(f0-1),
                         damp_effect=abs(f1-1)-abs(star*u1/FIELD-1),
                         k0=k0/ENTROPY-1, k1=k1/ENTROPY-1, k_transport=(k1-k0)/ENTROPY))
        weight.append(v0)
    require(closure <= 1e-10, "per-cell field and density budget")
    for i, row in zip(cells, rows):
        j, value = read(lines, "PAID", 2)
        k, = numbers([value])
        require(j == i and k > 0, "post-heat entropy")
        row.update(k2=k/ENTROPY-1, k_close=k/ENTROPY-1-row["k1"])
    replay = read(lines, "REPLAY", 4)
    hashes(replay)
    require(replay[:2] == replay[2:], "tracers changed the trajectory")
    return Step(time, dt, len(rows), measure(rows, weight), budget, closure)


def control(text):
    lines = iter(text.split(" ... ", 1)[1].splitlines())
    result = step(lines, 0.02)
    require(next(lines) == "ok" and result.samples == 512, "damped control")
    return result


def spatial(lines, n, primary):
    ids, weight, rows, bins = set(), [], [], []
    for line in lines:
        if not line.startswith("BIN "):
            break
        _, i, *parts = line.split()
        x, v, rho, p, b = numbers(parts)
        require(i not in ids and min(v, rho, p) > 0 and abs(x)*6/n < .3*SPEED*.6, "core cells")
        ids.add(i)
        weight.append(v)
        density = rho/RHO-1
        f = b/(FIELD*rho)-1
        rows.append(dict(rho=density, p=p/PRESSURE-1, Bz=b/(RHO*FIELD)-1,
                         entropy=(p/rho**(5/3))/ENTROPY-1, Bz_per_mass=f, product=f*density))
        bins.append((x, v, f, density))
    require(line.startswith("FINAL "), "missing final restart")
    _, t, steps, *sha = line.split()
    require(float(t) == .6 and int(steps) == primary.steps and len(sha) == 2, "final time")
    hashes(sha)
    require(next(lines) == "ok", "missing endpoint")
    volume, recorded = primary.zones["core"]
    require(abs(fsum(weight)/volume-1) <= 1e-10, "core volume")
    measured = measure(rows, weight)
    for k in ("rho", "p", "Bz", "Bz_per_mass", "entropy"):
        require(max(abs(x-y) for x, y in zip(measured[k], recorded[k])) <= 1e-10, k + " moments")
    f, rho = measured["Bz_per_mass"], measured["rho"]
    covariance = measured["product"].bias-f.bias*rho.bias
    corr = covariance / sqrt((f.rms**2-f.bias**2)*(rho.rms**2-rho.bias**2))
    share = fsum(v*abs(e) for x,v,e,_ in bins if abs(x) < 1) / (volume*f.mae)
    size = fsum(v for x,v,_,_ in bins if abs(x) < 1) / volume
    return dict(count=len(bins), inner_volume=size, inner_error=share,
                covariance=covariance, correlation=corr), bins


class Result(NamedTuple):
    run: object
    initial: tuple
    switch: tuple
    probes: list
    spatial: dict
    bins: list


def profile(label, text):
    # All four physical windows and the five checkpoints use the original reader.
    regular = [s for s in text.splitlines() if s.startswith(("STATE ", "REGION ", "STOP ")) or
               " ... START " in s or s == "ok"]
    run = parse("\n".join(regular), label, FIELD)
    mode, raw_n = label.split("-")
    n = int(raw_n)
    complete = run.stop is None
    lines = iter(text.split(" ... ", 1)[1].splitlines())
    read(lines, "START", 8)
    initial = tuple(read(lines, "INPUT", 4))
    hashes(initial[2:])
    require(initial[2] == run.gas and numbers(initial[:2]) == (0, 0), "initial state")
    read(lines, "STATE", 13)
    read(lines, "REGION", 11)
    first = next(lines)
    if first.startswith("STOP "):
        require(not complete, "early stop")
        return Result(run, initial, (), [], {}, [])
    prev, target = numbers(read(iter([first]), "PRIOR", 2))
    switch = tuple(read(lines, "SWITCH", 4))
    hashes(switch[2:])
    require(abs(target-12/n/SPEED) <= 1e-14 and prev < target <= float(switch[0]), "switch")
    probes = []
    for tick, state in zip((.125, .30, .45, .60), run.snapshots[1:]):
        read(lines, "STATE", 13)
        read(lines, "REGION", 11)
        if tick >= .30:
            for _ in range(4):
                read(lines, "REGION", 23)
        if tick in (.125, .30):
            probe = step(lines, tick, state)
            if tick == .30:
                original = state.zones["core"][1]["Bz_per_mass"]
                require(max(abs(x-y) for x,y in zip(probe.values["before"], original)) <= 1e-10,
                        "frozen core and ordinary core differ")
            if mode in ("fixed", "park"):
                require(probe.values["volume"].rms <= 1e-10, "fixed mesh volume change")
            probes.append(probe)
    data, bins = spatial(lines, n, run.snapshots[-1]) if complete else ({}, [])
    return Result(run, initial, switch, probes, data, bins)
