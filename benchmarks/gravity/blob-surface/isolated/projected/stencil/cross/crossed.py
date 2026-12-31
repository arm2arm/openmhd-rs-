"""Cross the recorded mass and momentum transfers with both opening choices."""
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
LIMIT = 1e-10
MODES = ("live", "stencil")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def bound(terms, need):
    """Terms are reduced mass, raw relative velocity, centered target, opposing impulse."""
    require(terms and math.isfinite(need)
            and all(mu > 0 and all(map(math.isfinite, (mu, v, c, u))) for mu, v, c, u in terms),
            "invalid pair or work")
    a = math.fsum(mu*c*c for mu, _, c, _ in terms)
    raw = math.fsum(mu*v*v for mu, v, _, _ in terms)
    b = raw - 2*need
    last = [sorted([v, 0., v-u/mu])[1] for mu, v, _, u in terms]
    cap = math.fsum(mu*(v*v-y*y)/2 for (mu, v, _, _), y in zip(terms, last))
    row = dict(need=need, capacity=cap, centered_gap=(a-b)/2, centered_norm=a, required_norm=b,
               margin=cap-need, reversed=sum(v*c <= 0 and v != y
                                           for (_, v, c, _), y in zip(terms, last)))
    if a <= 0 or b < 0:
        return dict(row, minimum=None, achieved=False, reason="unsupported radius")
    x = math.sqrt(b/a)
    minimum = (math.sqrt(b)-math.sqrt(a))**2
    violations, active, saving, error = [], 0, [], []
    for (mu, v, c, _), endpoint in zip(terms, last):
        y = x*c
        violations.append(max(0., min(v, endpoint)-y, y-max(v, endpoint)))
        active += int(min(abs(v-y), abs(y-endpoint)) <= LIMIT)
        saving.append(mu*(v*v-y*y)/2)
        error.append(mu*(y-c)**2)
    residual = abs(math.fsum(saving)-need)
    require(residual < LIMIT and abs(math.fsum(error)-minimum) < LIMIT, "radial witness")
    if need <= LIMIT:
        reason = "overshoot" if need < -LIMIT else "unresolved target"
    elif cap-need <= LIMIT:
        reason = "insufficient capacity"
    elif max(violations) >= LIMIT:
        reason = "outside interval"
    else:
        reason = "attained"
    return dict(row, minimum=minimum, factor=x, work_error=residual, active=active,
                violation=max(violations), achieved=reason == "attained", reason=reason)


def split(hh, hs, sh, ss, old_error, new_error):
    """Sum opening, transport and excess terms with a symmetric attribution."""
    opening = ((hs-hh)+(ss-sh))/2
    transport = ((sh-hh)+(ss-hs))/2
    interaction = (ss-sh)-(hs-hh)
    excess = (new_error-ss)-(old_error-hh)
    require(min(old_error-hh, new_error-ss) > -LIMIT, "invalid work bound")
    require(abs((new_error-old_error)-opening-transport-excess) < LIMIT, "decomposition")
    return dict(hh=hh, hs=hs, sh=sh, ss=ss, old=old_error, new=new_error,
                opening=opening, transport=transport, interaction=interaction,
                excess=excess, change=new_error-old_error)


def replay_step(grid, before, after, prev, work, faces, trial, ledger, recorded):
    import measure as m
    from measure import check, iso
    pairs, h = check.opposite(grid), grid.dt/2
    start, finish = m.gradient(grid, prev.phi), m.gradient(grid, work.phi)
    shifts = []
    for i, j, k in pairs:
        opposite = check.half_difference(before, i, j, k)
        change = (opposite/2 if trial == "live" else
                  m.reduced(before, i, j)*m.error(before, start, i, j, k))
        require(min(0., opposite)-LIMIT < change < max(0., opposite)+LIMIT, "opening interval")
        shifts.append((i, j, k, change))
    opened = check.modify(before, shifts)
    raw = check.raw_momentum(opened, after, faces, grid.dt)
    ko = math.fsum(iso.kinetic(c, grid.dt, 1)[1] for c in opened)
    kc = math.fsum(iso.kinetic(c, grid.dt, -1)[1] for c in raw)
    release = math.fsum(iso.face_work(faces, prev.phi, work.phi))
    terms, actual = [], []
    for i, j, k in pairs:
        mu = m.reduced(raw, i, j)
        v = raw[i].q[k+1]/raw[i].q[0] - raw[j].q[k+1]/raw[j].q[0]
        c = v - h*m.error(raw, finish, i, j, k)
        u = h*check.half_difference(raw, i, j, k)
        terms.append((mu, v, c, u))
        y = after[i].q[k+1]/after[i].q[0] - after[j].q[k+1]/after[j].q[0]
        actual.append(mu*(y-c)**2)
    row = bound(terms, ko+kc-release)
    _, row["opening_error"] = m.mismatch_terms(pairs, before, opened, start, h)
    if ledger == trial:
        row["actual_error"] = math.fsum(actual)
        require(abs(row["opening_error"]-recorded["actual_opening"]) < LIMIT
                and abs(row["actual_error"]-recorded["actual_closing"]) < LIMIT
                and abs(row["need"]-recorded["need"]) < LIMIT
                and abs(row["capacity"]-recorded["capacity"]) < LIMIT, "historical diagonal")
        if ledger == "stencil" and row["achieved"]:
            require(abs(row["factor"]-recorded["factor"]) < LIMIT
                    and abs(row["minimum"]-row["actual_error"]) < LIMIT, "minimum not attained")
    return row


def history(key):
    import measure as m
    from measure import iso, numbers, surface
    mode, seed, spin, n = key.split("-")
    require(mode in MODES and n == "8", "unregistered history")
    prior = json.loads(gzip.decompress(Path("previous.gz").read_bytes()))
    require(prior["name"] == key[:-2] and prior["passed"] and prior["accepted"] == 32, "prior")
    for filename, field in [("record.faces", "sha256"), ("work.txt", "work_sha256"),
                            ("solver.txt", "stdout_sha256")]:
        require(sha256(Path(filename).read_bytes()).hexdigest() == prior[field], "native digest")
    grid = surface.Grid(8, 32, 1/256, cube=True)
    rows = []
    with Path("record.faces").open("rb") as a, Path("work.txt").open("rb") as b:
        left, right = iso.Native(a), iso.Native(b)
        start, _ = iso.field.opening(left, spin+"-gravity", grid, seed == "guide")
        initial = iso.spin_grid.fluid_digest((c.q, c.b) for c in start)
        require(initial == prior["initial_sha256"], "initial state")
        header = [mode.upper()+"_SEAM_V1", mode, seed, spin, n, "32"]
        require(numbers(right, header, 2) == (grid.dt, iso.EPS), "header")
        prev = iso.work_frame(right, 0, grid)
        for j, recorded in enumerate(prior["steps"], 1):
            numbers(left, ["STEP", str(j)], 0)
            faces = {k[:2]: surface.transfer(numbers(left, ["F", *map(str, k)], 16), grid.dt)
                     for k in grid.faces}
            end = surface.frame(left, j, "gravity", grid=grid)
            require(numbers(right, ["SCALE", str(j)], 1) == (recorded["factor"],), "factor")
            work = iso.work_frame(right, j, grid)
            rows.append({trial: replay_step(grid, start, end, prev, work, faces, trial, mode, recorded)
                         for trial in MODES})
            start, prev = end, work
        for stream in (left, right):
            numbers(stream, ["END", "32"], 0)
            require(not stream.read(1), "data after end")
    return dict(key=key, initial=initial, rows=rows)


if __name__ == "__main__":
    print(json.dumps(history(sys.argv[1]), sort_keys=True, allow_nan=False, separators=(",", ":")))
