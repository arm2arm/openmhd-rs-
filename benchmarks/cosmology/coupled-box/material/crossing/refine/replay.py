"""Full archive replay and fixed-label comparisons. No time evolution is performed."""
from contextlib import contextmanager
from hashlib import sha256
import json
import math
import sys

from refine import (BASE, HERE, CLOCKS, ENDS, MODES, N, TAGS, c, front, inventory,
                    key, m, measure, names, packet, precursor, prior, require,
                    restrict, stream, thermal)


# Existing completed trajectories supply matched references. The 64/192 failure
# of the original stream remains a separate recorded outcome.
PINS = {
    "smooth": ("220b6032a7ae602deb84418342ce62d9009a936478515fb29b5273b8be471d31",
               "9db0e3a24ca6c867d4d8629bd146054b2fefb94aba1c83e98f3fd423607356fd"),
    "relaxed": ("3543e64083f59aed41f45b2cc07779eaff2cb348b4b3b7975e974e5e6ea93d37",
                "9916910bf35b7393c0fca154c705a25fd77cfa7ce922c389931ccc2acd4bdbd3"),
}
ENTROPY = "85d10c39c68783bb1639cbe7c326d4974f27cc12304e804dacdbd039030e3071"


def read(path, pin=None):
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    require(pin is None or pin == digest, "changed reference "+path.name)
    return json.loads(raw, object_pairs_hook=c.unique), digest


def records(raw, mode, n, clock, end):
    """The first record is the initial state, without step data or path loads."""
    count = clock*end//192
    reader = m.Reader(raw.decode("ascii"))
    tag = "PAIRED_V1" if mode == "paired" else TAGS[mode].decode()
    m.check(reader.row(f"{tag} {n} {clock} {count}", 3), (m.EPS, m.GAMMA, m.K0), "model")
    labels = [reader.row(f"INITIAL {i}", 6) for i in range(n)]
    start = reader.state(0, n)
    m.check((start.a,), (m.A0,), "initial epoch")
    m.initial(labels, start)
    yield start, None, None
    for j in range(1, count+1):
        info = m.Step(*reader.row(f"STEP {j}", 13))
        m.check(info[:5], m.factors(j, clock), "Einstein-de Sitter integrals")
        loads = [m.Load(*reader.row(f"LOAD {i}", 4)) for i in range(n)]
        state = reader.state(j, n)
        m.check((state.a,), (info.b,), "recorded epoch")
        yield state, info, loads
    reader.row(f"END {count}", 0)
    require(next(reader.lines, None) is None, "trailing records")


def reference(mode):
    """Read only the two digest-pinned 64/384 histories. Use their original packet checks."""
    if mode == "smooth":
        folder, reader, end = BASE.parent/"precursor", precursor, 98
        name = reader.key(64, 384, end)
        args = (64, 384, end)
    else:
        folder, end = BASE/"relaxed", 192
        sys.path.insert(0, str(folder))
        import relaxed as reader
        name = reader.key(384, end)
        args = (384, end)
    rows = folder/"rows"
    meta, _ = read(rows/"provenance.json", PINS[mode][0])
    report, _ = read(folder/f"through-{end}.json", PINS[mode][1])
    job, case = meta["runs"][name], report["cases"][name]
    binary = meta["binaries"]["sheet-force"]
    require(report["through"] == end and report["passed"] and case["passed"]
            and report["binary"] == binary and report["revision"] == meta["revision"]
            and case["steps"] == 2*end
            and all(job[k] == case[k] for k in ("archived_sha256", "output_sha256")),
            "unreleased reference")
    raw = reader.packet((rows/(name+".txt.gz")).read_bytes(), job, binary, *args)
    states = [s for s, _, _ in records(raw, mode, 64, 384, end)]
    if mode == "relaxed":
        entropy, _ = read(folder/"entropy.json", ENTROPY)
        screen = measure(states, 384)["screen"]
        require(entropy["decision_sha256"] == PINS[mode][1]
                and all(screen[k] == entropy["cases"][name][k] for k in
                        ("counts", "segments", "simultaneous_steps", "after_reversal"))
                and screen["original_counts"] == case["profiles"]["screen"]["counts"],
                "changed earlier jump screen")
    return states


@contextmanager
def evaluator(field):
    """Use one field evaluator throughout a serial call, including m.path. Restore on errors."""
    original = m.field
    try:
        m.field = field
        yield
    finally:
        m.field = original


def crosscheck(states, scalar):
    """Both scalar and vector evaluations see the exact same native positions."""
    def sample():
        values = []
        for state in (states[0], states[-1]):
            gas, dm = m.field([u.x for u in state.gas], [u.m for u in state.gas],
                              [p.x for p in state.dm], [p.m for p in state.dm])
            values.extend(v for group in (gas, dm) for row in group for v in row)
        for order in (4, 8):
            values.extend(m.path(states[0], states[1], order))
        return values

    if m.field is scalar:
        return None
    fast = sample()
    with evaluator(scalar):
        oracle = sample()
    return m.check(fast, oracle, "scalar versus vector field and loads", 1e-11)


def audit(raw, mode, clock, end, scalar, *, coupled=None):
    """Reconstruct every state, load, path, impulse and work term of one new history."""
    smooth = mode == "smooth"
    require((mode == "paired") == (coupled is not None), "pressure law or mode")
    states, boundaries, steps, iterations, residuals = [], [], [], [], []
    for j, (state, info, loads) in enumerate(records(raw, mode, N, clock, end)):
        try:
            states.append(state)
            row = (precursor.measure if smooth else stream.boundary)(state, states[0])
            if smooth:
                require(row["physical_pass"] and row["isentropic"], "smooth entropy")
            boundaries.append(row)
            if j:
                args = (states[-2], state, boundaries[-2], row, info, loads)
                step = m.advance(*args) if smooth else stream.advance(*args, coupled=coupled)
                steps.append(step)
                iterations.append(int(info.iterations))
                residuals.append(info.dq)
        except (ValueError, ArithmeticError) as exc:
            name = f"paired-{N}-{clock}-{end}" if mode == "paired" else key(mode, clock, end)
            raise ValueError(f"{name} step {j}: {exc}") from exc
    require(len(steps) == end*clock//192 and len(states) == len(steps)+1, "step inventory")
    # Keep signed work and extrema from every interval, including repeated prefixes.
    totals = ("binding_change", "kinetic_change", "internal_change", "gravity_work", "pressure_work",
              "pressure_residual", "work_chain", "mech_residual", "expansion_residual",
              "expansion_prediction", "expansion_mismatch")
    if not smooth:
        totals += ("heat", "excess_internal")
    signed = {k: math.fsum(s[k] for s in steps) for k in totals}
    largest = {k: max(abs(s[k]) for s in steps) for k in steps[0] if k != "a"}
    largest.update({k: max(abs(s[k]) for s in boundaries)
                    for k in ("momentum", "net_force", "max_field_error")})
    first = next((dict(step=j, a=b["a"], i=b["dm_min_i"], value=b["dm_min_spacing"])
                  for j, b in enumerate(boundaries) if b["dm_min_spacing"] <= 0), None)
    extrema = {}
    for pick, fields in ((min, ("min_k", "min_pressure", "dm_min_spacing", "thermal_ratio",
                                "gas_min_width" if smooth else "min_width")),
                         (max, ("max_k", "max_density", "central_density", "central_pressure"))):
        for k in fields:
            j = pick(range(len(boundaries)), key=lambda i: boundaries[i][k])
            extrema[k] = dict(step=j, value=boundaries[j][k])
    if smooth:
        for k in ("max_abs_k_error", "thermal_error", "max_jump_over_sound", "max_compression_rate"):
            j = max(range(len(boundaries)), key=lambda i: boundaries[i][k])
            extrema[k] = dict(step=j, value=boundaries[j][k])
    else:
        i = min(range(len(steps)), key=lambda j: steps[j]["min_ratio"])
        extrema["min_ratio"] = dict(step=i+1, value=steps[i]["min_ratio"])
    item = dict(mode=mode, n=N, clock=clock, end=end, steps=len(steps), boundaries=len(states),
                initial=boundaries[0], final=boundaries[-1], first_nonpositive_dm=first,
                extrema=extrema, max_abs=largest, signed_totals=signed, iterations=iterations,
                undamped_residual=residuals, support16=restrict(states[-1], 16),
                scalar_crosscheck_max=crosscheck(states, scalar), passed=True)
    if not smooth:
        item.update(profiles=measure(states, clock), step_heat=[s["heat"] for s in steps],
                    step_excess_internal=[s["excess_internal"] for s in steps])
    return item, states


def differences(first, second, n):
    """Signed fine minus coarse on fixed initial material labels, at the same epoch."""
    m.check((first.a,), (second.a,), "comparison epoch")
    a, b = restrict(first, n), restrict(second, n)
    m.check(a["mass"], b["mass"], "unmatched gas masses")
    for state, group in ((first, a), (second, b)):
        stride = len(state.dm)//n
        group["gas_x"] = [s.x for s in state.gas[::stride]]
        group["dm_x"] = [s.x for s in state.dm[::stride]]
        group["dm_q"] = [s.q for s in state.dm[::stride]]
        require(len(group["dm_x"]) == n == len(group["gas_x"]), "nested label inventory")
    return {k: [y-x for x, y in zip(a[k], b[k])] for k in a}


def paired(first, second, multiple, screens=None):
    """Compare every common boundary. The material bins are those of the first grid."""
    n = len(first[0].gas)
    require(multiple in (1, 2) and len(second)-1 == multiple*(len(first)-1), "clock coverage")
    peaks = {}
    for j, state in enumerate(first):
        signed = differences(state, second[multiple*j], n)
        for k, values in signed.items():
            i = max(range(n), key=lambda i: abs(values[i]))
            if k not in peaks or abs(values[i]) > peaks[k]["abs"]:
                peaks[k] = dict(abs=abs(values[i]), signed=values[i], i=i, step=j, a=state.a)
    norms = {k: dict(max_abs=max(map(abs, values)), mean_abs=math.fsum(map(abs, values))/n,
                     rms=math.sqrt(math.fsum(v*v for v in values)/n)) for k, values in signed.items()}

    def endpoint(s):
        return dict(final=dict(a=s.a), support16=restrict(s, 16))

    result = dict(common_boundaries=len(first), intervals=n, peak=peaks, final=norms,
                  final_signed=signed, support16=precursor.difference(endpoint(first[-1]), endpoint(second[-1])))
    if screens:
        older, newer = screens
        right = {row["step"]: row for row in newer["track"]}
        track = []
        for row in older["track"]:
            j = row["step"]
            other = right[j*multiple]
            m.check((row["a"],), (other["a"],), "front epochs")
            record = dict(step=j, a=row["a"])
            for side, sign in front.SIDES:
                x, y = row[side]["x"], other[side]["x"]
                record[side] = dict(coarse=x, fine=y, outward_difference=None if x is None or y is None
                                    else sign*(y-x), coarse_joint=row[side]["joint"],
                                    fine_joint=other[side]["joint"])
            track.append(record)
        require(len(track) == sum(state.a > .4 for state in first), "front coverage")
        simultaneous = set(newer["simultaneous_steps"])
        result.update(fronts=track, both_grids_or_clocks=[j for j in older["simultaneous_steps"]
                                                        if j*multiple in simultaneous])
    return result


def release(directory, meta, binary, clock, through):
    """Verify all shorter records before spending time on the two gravity rules."""
    def load(mode, end):
        name = key(mode, clock, end)
        return packet((directory/(name+".txt.gz")).read_bytes(), meta["runs"][name],
                      binary, mode, clock, end)

    smooth = load("smooth", 98)
    previous = None
    prefixes = {}
    for end in ENDS:
        if end > through:
            break
        raw = load("relaxed", end)
        if previous is not None:
            e, prior_raw = previous
            prefixes[str(e)] = c.prefix(prior_raw, raw, N, clock, e, end)
        previous = end, raw
    opening = c.opening(smooth, raw, N, clock, through)
    return dict(smooth=smooth, relaxed=raw), opening, prefixes


def review(directory, through, scalar_only=False):
    meta, _ = read(directory/"provenance.json")
    binary = inventory(meta, (p.name for p in directory.glob("refine-*")), through)
    previous = None
    for end in ENDS:
        if end >= through:
            break
        report, digest = read(directory.parent/f"through-{end}.json")
        prior(report, meta, end, previous)
        previous = digest

    baseline = reference("relaxed")[:2*through+1]
    coarse = measure(baseline, 384)
    history, cases, heating, starts = {}, {}, {}, set()
    scalar = m.field
    if scalar_only:
        field = scalar
    else:
        import fast
        field = fast.field
    with evaluator(field):
        for clock in CLOCKS:
            raw, start, prefixes = release(directory, meta, binary, clock, through)
            starts.add(start)
            for mode in MODES[through]:
                name = key(mode, clock, through)
                job = meta["runs"][name]
                result, states = audit(raw[mode], mode, clock, through, scalar)
                result.update(archived_sha256=job["archived_sha256"], output_sha256=job["output_sha256"],
                              initial_sha256=start, prefix_sha256=prefixes if mode == "relaxed" else {})
                cases[name], history[mode, clock] = result, states
            if through == 98:
                heating[str(clock)] = thermal(history["smooth", clock][-1], history["relaxed", clock][-1])
            del raw
    require(len(starts) == 1 and cases.keys() == names(through), "initial identity or release inventory")

    def screen(clock):
        return cases[key("relaxed", clock, through)]["profiles"]["screen"]

    pair = history["relaxed", 384], history["relaxed", 768]
    grid = paired(baseline, pair[0], 1, (coarse["screen"], screen(384)))
    time = paired(*pair, 2, (screen(384), screen(768)))
    result = dict(through=through, binary=binary, revision=meta["revision"], prior_sha256=previous,
                  cases=cases, reference_pins=PINS, reference_entropy_sha256=ENTROPY,
                  reference_profiles=coarse, grid=grid, time=time, passed=True)
    if through == 98:
        original = reference("smooth")
        control = history["smooth", 384], history["smooth", 768]
        result.update(heating=heating, reference_heating=thermal(original[-1], baseline[-1]),
                      smooth_grid=paired(original, control[0], 1), smooth_time=paired(*control, 2))
    return result
