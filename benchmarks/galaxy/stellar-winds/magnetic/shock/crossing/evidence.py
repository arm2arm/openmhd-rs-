"""Reconstruct paired labels and the three logarithmic budgets from the receipts."""
from functools import lru_cache
from hashlib import sha256
from math import floor, log
from struct import pack
from typing import NamedTuple

from campaign import MODES, SEEDS, SIZES, cases, receipts, require
from budget import FIELD, RHO, PRESSURE, ENTROPY, SPEED, hashes, parse, read
from convergence import numbers
import trial

GAMMA = 5/3
PHASES = ("START", "PRE", "POST", "TWO", "FOUR", "END")


@lru_cache(maxsize=None)
def tile(seed):
    """The registered LCG generates three offsets in site order."""
    points = []
    digest = sha256()
    for i in range(512):
        point = []
        for j in (i % 8, i//8 % 8, i//64):
            seed = (6364136223846793005*seed+1442695040888963407) % 2**64
            v = (j+.5 + .4*((seed >> 11)/2**53-.5))/8.
            digest.update(pack("<d", v))
            point.append(v)
        points.append(point)
    return digest.hexdigest(), points


@lru_cache(maxsize=None)
def initial_sites(seed, n, quiet):
    _, points = tile(seed)
    side = 48./n
    digest = sha256()
    for block in range(n//8):
        for point in points:
            for axis, v in enumerate(point):
                if quiet:
                    center = floor(8*v)+.5
                    v = (center+.1*(8*v-center))/8.
                digest.update(pack("<d", (v+(block if axis == 0 else 0))*side))
    return digest.hexdigest()


class Result(NamedTuple):
    run: object
    initial: tuple
    switch: tuple
    final: tuple
    calls: int
    steps: int
    cells: dict
    exits: int
    worst: dict


def check(worst, key, amount):
    worst[key] = max(worst.get(key, 0.), abs(amount))
    require(abs(amount) <= 1e-10, key + " residual")


def point(items, first, n, worst):
    t, x, m, v, p, b, vx, gas, heat, other = numbers(items)
    require(min(m, v, b, p) > 0, "positive tracked states")
    rho = m/v
    f = b / (FIELD*rho)
    k = p / rho**GAMMA
    initial = first or dict(m=m, v=v, bz=b, F=f, K=k)
    mass = log(m/initial["m"])
    volume = log(v/initial["v"])
    field = log(b/initial["bz"])
    check(worst, "field", log(f/initial["F"]) - (field+volume-mass))
    check(worst, "entropy", log(k/initial["K"])-gas-heat-other)
    log_k, log_p, log_b = log(k/ENTROPY), log(p/PRESSURE), log(b/(FIELD*RHO))
    check(worst, "shock", log(f)-log_b-(log_k-log_p)/GAMMA)
    return dict(t=t, x=x, travel=t*SPEED*n/6, distance=x*n/6, m=m, v=v, rho=rho, p=p, bz=b, vx=vx,
                F=f, K=k, F_error=f-1., K_up=k/.6-1., K_error=k/ENTROPY-1., Bz_error=b/(FIELD*RHO)-1.,
                p_error=p/PRESSURE-1., rho_error=rho/RHO-1., log_f=log(f), log_k=log_k,
                log_p=log_p, log_b=log_b, transport=gas, heat=heat, other=other,
                log_mass=mass, log_volume=volume, log_field=field)


def history(lines, n, worst):
    event = {}
    for expected in PHASES:
        item, *data = read(lines, "AT", 11)
        require(item == expected, "crossing inventory")
        event[item] = point(data, event.get("START"), n, worst)
    a, pre, post, two, four, end = event.values()
    require(a["t"] == 0 and 0 <= pre["t"] < post["t"] <= end["t"], "clock")
    check(worst, "endpoint", end["t"]-.6)
    require(abs(pre["distance"]) > pre["travel"] and abs(post["distance"]) <= post["travel"]+1e-12,
            "first crossing bracket")
    require(2 <= two["travel"]+1e-12 and 4 <= four["travel"]+1e-12 and
            two["t"] < four["t"] <= end["t"], "shock travel")
    for value in (a["F_error"], a["K_up"], a["m"]/a["v"]-1.,
                  a["transport"], a["heat"], a["other"]):
        check(worst, "initial", value)
    return event


def digest(line, marker):
    words = read(iter([line]), marker, 4)
    hashes(words[2:])
    return tuple(words)


def profile(mode, n, seed, text):
    # The same region and conservation reader used for the previous two studies.
    regular = [s for s in text.splitlines() if s.startswith(("STATE ", "REGION ", "STOP ")) or
               " ... START " in s or s == "ok"]
    run = parse("\n".join(regular), f"{mode}-{n}", FIELD)
    records = text.split(" ... ", 1)[1].splitlines()
    current, draws, sites = read(iter([records[1]]), "SEED", 3)
    require(int(current) == seed and draws == tile(seed)[0], "tile identity")
    require(sites == initial_sites(seed,n,mode in ("quiet","quietlocal")), "all site coordinates")
    initial = digest(records[2], "INPUT")
    require(initial[2] == run.gas and numbers(initial[:2]) == (0.,0.), "input")
    if run.stop is not None:
        return Result(run, initial, (), (), 0, 0, {}, 0, {})
    tail = iter(line for line in records[3:] if not line.startswith(("STATE ", "REGION ")))
    prev, target, calls = numbers(read(tail, "RESTORE", 3))
    switch = digest(next(tail), "SWITCH")
    require(prev < target <= float(switch[0]) and abs(target-12/n/SPEED) < 1e-14, "switch time")
    require(calls.is_integer() and (calls > 0) == mode.endswith("local"), "temporary local heat")
    final = digest(next(tail), "FINAL")
    require(numbers(final[:2]) == (.6, run.snapshots[-1].steps), "endpoint")
    steps, total = map(int, read(tail, "HISTORY", 2))
    require(steps >= run.snapshots[-1].steps and total == calls, "heat restored and history")
    cells, exits, worst = {}, 0, {}
    for slot in range(256):
        name, count = map(int, read(tail, "LABEL", 2))
        col = n//2-2+slot//64
        expected = 512*(col//8) + (slot%64)*8 + col%8
        require(expected == name and count >= 0, "original gas ID")
        exits += count
        points = history(tail, n, worst)
        require(abs(points["START"]["distance"]-(col+.5-n/2)) < .5, "initial column")
        cells[name] = points
    require(next(tail) == "ok", "complete history")
    return Result(run, initial, switch, final, int(calls), steps, cells, exits, worst)


def previous(mode, n, result):
    tag = f"{mode}-{n}"
    raw = trial.packet("profiles",tag,dict(trial.commands("profiles"))[tag])
    for key in ("INPUT", "SWITCH", "FINAL"):
        old = digest(next(line for line in raw.splitlines() if line.startswith(key+" ")),key)
        current = {"INPUT":result.initial, "SWITCH":result.switch, "FINAL":result.final}[key]
        require(current == old, "archived seed-11 " + key)
    # The END observer runs before the last gravity kick. Match its cells
    # against the independent post-kick core dump without assuming sort order.
    by_volume = {}
    for line in raw.splitlines():
        if line.startswith("BIN "):
            x, v, rho, p, b = numbers(line.split()[2:])
            require(v not in by_volume, "ambiguous archived volume")
            by_volume[v] = x, rho, p, b
    for track in result.cells.values():
        q = track["END"]
        old = by_volume.pop(q["v"])
        current = q["distance"], q["rho"], q["p"], q["bz"]
        check(result.worst, "archive_cell", max(abs(x-y) for x,y in zip(old,current)))


def controls(records):
    for seed in SEEDS:
        require(f"TILE {seed} {tile(seed)[0]}\n" in records["labels"], "tile preflight")
    require(len({tile(seed)[0] for seed in SEEDS}) == len(SEEDS), "distinct tiles")
    jump = records["balance"].split(" ... BALANCE ", 1)[1].splitlines()[0]
    require(numbers(jump.split()) == (FIELD, RHO, PRESSURE, SPEED), "downstream reference")
    data = records["payment"].split(" ... ", 1)[1].splitlines()
    for site, line in zip(("true", "false"), data[:2]):
        direct, count, value = read(iter([line]), "PLACEMENT", 3)
        require(direct == site and (int(count) == 1 if site == "true" else int(count) > 1),
                "local and shared payment")
        require(abs(float(value)-1e-5) <= 1e-14, "known payment")


def verify():
    records = receipts()
    controls(records["controls"])
    rows = {k: profile(*k, records["profiles"]["-".join(map(str,k))]) for k in cases()}
    for n in SIZES:
        for seed in SEEDS:
            a = rows["flow", n, seed]
            b = rows["quiet", n, seed]
            require(a.initial != b.initial, "identical mesh variation")
            if a.cells and b.cells:
                require(list(a.cells) == list(b.cells), "unmatched labels")
            for mode in MODES[:2]:
                r = rows[mode,n,seed]
                if seed == 11 and r.run.stop is None:
                    previous(mode,n,r)
                if n == 192:
                    alt = rows["local" if mode == "flow" else "quietlocal",n,seed]
                    require(r.initial == alt.initial, "unmatched placement input")
                    if r.cells and alt.cells:
                        require(list(r.cells) == list(alt.cells), "unmatched control labels")
                        # The initial hashes precede sorting and the first zero-work
                        # settlement. Track its roundoff separately in the observer.
                        initial_delta = max(abs(r.cells[i]["START"][q]-alt.cells[i]["START"][q])
                                            for i in r.cells for q in ("F", "K", "p", "rho", "bz"))
                        check(alt.worst, "first_settlement", initial_delta)
    return rows
