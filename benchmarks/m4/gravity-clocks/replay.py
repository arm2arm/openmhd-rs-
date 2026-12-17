"""Audit one periodic gravity trajectory from its native example's stdout."""
from dataclasses import dataclass
import math
import re


def require(ok, label):
    if not ok:
        raise ValueError(label)


def numbers(parts):
    values = tuple(map(float, parts))
    require(all(map(math.isfinite, values)), "nonfinite state")
    return values


def compare(x, y, label, tol=1e-10):
    require(len(x) == len(y) and all(abs(a-b) <= tol for a, b in zip(x, y)), label)


@dataclass
class State:
    total: tuple
    potential: float
    divergence: tuple
    particles: list
    cells: dict


def snapshot(take, i, t, size):
    u, = numbers(take("POTENTIAL", 3, i))
    time, *values = numbers(take("ENDPOINT", 11, i))
    require(time == t, "endpoint epoch")
    dm = [numbers(take("STATE", 8, j)) for j in range(64)]
    require(all(0 <= x < 1 for p in dm for x in p[:3]), "particle positions")
    cells = {}
    total = [0.]*5
    volume = 0.
    for _ in range(size):
        ns, j, *parts = take("CELL", 20)
        key = (int(ns), int(j))
        row = numbers(parts)
        require(key not in cells and min(key) >= 0 and row[3] > 0 and row[4] > 0
                and row[-1] > 0, "cell state")
        cells[key] = row
        volume += row[3]
        for k, v in enumerate(row[4:9]):
            total[k] += v
    require(abs(volume-1) < 1e-10, "volume closure")
    for p in dm:
        # The fixture has 64 equal particles with total mass four at a=1.
        total[0] += 1/16
        for k, v in enumerate(p[3:]):
            total[k+1] += v/16
        total[4] += sum(x*x for x in p[3:])/32
    compare(total, values[:5], "component inventory", 2e-13)
    require(min(values[5:]) >= 0, "negative divergence norm")
    return State(tuple(values[:5]), u, tuple(values[5:]), dm, cells)


def replay(text, name, refinement):
    lines = text.splitlines()
    pos = 0

    def take(tag, length, *keys):
        nonlocal pos
        require(pos < len(lines), "incomplete run")
        parts = lines[pos].split()
        pos += 1
        prefix = [tag, *map(str, keys)]
        require(len(parts) == length and parts[:len(prefix)] == prefix, f"invalid {tag} row")
        return parts[len(prefix):]

    fine = name.endswith("-fine")
    path = name.removesuffix("-fine" if fine else "-held")
    require(path in ("adaptive", "contact", "boost", "prefix") and refinement in (1, 2, 4), "case")
    contact = path == "contact"
    prefix = path == "prefix"
    chain = prefix or contact
    count = (2 if chain else 4)*refinement
    width = 2.**(-11 if prefix else -8 if contact else -20)/refinement
    require(numbers(take("BLOCKS", 5, name, refinement, count)) == (width,), "duration")
    states = [snapshot(take, 0, 0., 27 if chain else 64)]
    metrics = dict(reaction=0., gcl=0., gas_work=0., particle_work=0., kick_error=0.,
                   energy=0., remap=0., solves=0, mixed=0, changed=0, deferred=0)
    if prefix:
        metrics["hydro"] = []
    for i in range(count):
        if i == count//2:
            resume = pos
        before = states[-1]
        opening = before.total
        potential = before.potential
        size = len(before.cells)
        edit = not chain and i % refinement == 0
        if edit:
            size = 65 if (i//refinement) % 2 == 0 else 64
            potential, *opening = numbers(take("EDIT", 9, i, size))
            compare(opening, before.total, "conservation during edit")
            metrics["remap"] += potential-before.potential
        gas_bins = list(map(int, take("BINS", 6, i, "G")))
        dark_bins = list(map(int, take("BINS", 6, i, "D")))
        require(dark_bins == ([0, 0, 64] if fine else [22, 21, 21]), "particle bins")
        if prefix:
            for _ in range(64//refinement):
                step = len(metrics["hydro"]) + 1
                row = take("HYDRO", 9, i, step)
                time, = numbers(row[:1])
                tick, ticks, cells, faces, mixed = map(int, row[1:])
                stage = (step-1) % 4
                require(time == step*2.**-17 and ticks > 0 and tick*4 == (stage+1)*ticks
                        and cells == (0, 9, 0, 27)[stage] and 0 <= mixed <= faces
                        and (cells > 0) == (mixed > 0), "fixed gas cadence")
                metrics["hydro"].append((time, tick, ticks, cells, faces, mixed))
        for tick in range(5):
            time, solves, *defect = numbers(take("FORCE", 8, i, tick))
            require(time == (i+tick/4)*width, "gravity epoch")
            require(solves == (1 if fine else 3-tick%2), "masked solves")
            metrics["solves"] += int(solves)
            peak = max(map(abs, defect))
            require(peak <= 1e-10, "net force")
            metrics["reaction"] = max(metrics["reaction"], peak)
        if contact and i == math.floor((3/8+1/2048)*refinement):
            for level in range(8, 11):
                steps, births, deaths, mixed, deferred, error = numbers(take("CONTACT", 9, i, level))
                counts = (steps, births, deaths, mixed, deferred)
                require(all(x.is_integer() and x > 0 for x in counts) and 0 <= error <= 1e-10,
                        "event replay")
                if level == 10:
                    require(births == deaths, "face inventory")
                    metrics["changed"] += int(births+deaths)
                    metrics["deferred"] += int(deferred)
        mixed, gcl, residual, gas, dark, first, last = numbers(take("WORK", 9, i))
        require(mixed.is_integer() and mixed > 0 and 0 <= gcl <= 1e-10
                and 0 <= residual <= 1e-10, "gas clocks")
        state = snapshot(take, i+1, (i+1)*width, size)
        states.append(state)
        require(first == potential and last == state.potential, "potential continuity")
        bins = [sum((2 if fine else key[1]%3) == level for key in state.cells) for level in range(3)]
        require(bins == gas_bins and (fine or min(gas_bins) > 0), "gas bins")
        a, b = before.cells.keys(), state.cells.keys()
        if edit:
            require((len(b-a), len(a-b)) == ((1, 0) if size == 65 else (0, 1)), "edit identities")
        else:
            require(a == b, "inventory changed during block")
        compare(state.total[:4], opening[:4], "mass or impulse")
        # Edits leave the collisionless particles unchanged. Compute their
        # kinetic work from the stored velocities independently of the gas.
        kinetic = sum((x*x-y*y)/32
                      for p, q in zip(state.particles, before.particles)
                      for x, y in zip(p[3:], q[3:]))
        change = state.total[4] - opening[4]
        work_error = max(abs(change-gas-dark), abs(kinetic-dark), abs(change-kinetic-gas))
        require(work_error <= 1e-10, "kick work")
        metrics["kick_error"] = max(metrics["kick_error"], work_error, residual)
        metrics["gas_work"] += gas
        metrics["particle_work"] += dark
        metrics["gcl"] = max(metrics["gcl"], gcl)
        metrics["mixed"] += int(mixed)
    if prefix:
        require(len(metrics["hydro"]) == 128 and metrics["hydro"][-1][0] == 2.**-10,
                "pre-contact duration")
    remainder = lines[resume:pos]
    take("RESUME", 1)
    require(lines[pos:pos+len(remainder)] == remainder, "restart changed trajectory")
    pos += len(remainder)
    parent, = take("PARENT", 2)
    final, = take("MATCH", 2)
    require(pos == len(lines) and parent != final and
            all(re.fullmatch(r"[a-f0-9]{64}", s) for s in (parent, final)), "checkpoint records")
    first, last = states[0], states[-1]
    require(first.particles != last.particles, "missing particle evolution")
    metrics["energy"] = last.total[4]-first.total[4]+last.potential-first.potential
    compare(last.total[:4], first.total[:4], "combined conservation")
    return states, metrics
