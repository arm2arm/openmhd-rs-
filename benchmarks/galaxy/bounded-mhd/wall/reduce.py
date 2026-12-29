"""Independent, fixed-profile B-WALL reduction. See POLICY.md for the wire format.

No candidate imports, root finder, oracle calls, or time advance. All decisions
are recomputed from the sealed literals and the separately collected W2/W4 rows.
"""

import argparse
import hashlib
import json
import math
import re
import sys
from copy import deepcopy
from decimal import Decimal as D, localcontext
from fractions import Fraction
from pathlib import Path


HERE = Path(__file__).resolve().parent
POLICY_HASH = "8cf4f3f52f2d5c76a5ad0a0fbd962a70348bc173cf3022dbaa56d281f805e406"
FIELDS_HASH = "61a7db9c6c7ba132aea8c6ee92fd56f9b00f5b977e79f29a1897ea860b4338d0"
REFERENCE = D("1e-13")
STATE = D("1e-10")
ALGEBRA = D("1e-12")
ZERO = (D(0),) * 3
DT = D("0.03125")
OFFSET = (D("0.125"), D("-0.25"), D("0.0625"))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def unique(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def nonfinite(token):
    raise ValueError(f"nonfinite JSON value {token}")


def parse(data):
    return json.loads(data, object_pairs_hook=unique, parse_float=D, parse_constant=nonfinite)


def records(data, label):
    rows = {}
    for line, raw in enumerate(data.splitlines(), 1):
        try:
            row = parse(raw)
            require(type(row) is dict and type(row.get("case")) is str, "missing case")
            case = row["case"]
            require(case not in rows, f"duplicate case {case!r}")
            rows[case] = row
        except ValueError as exc:
            raise ValueError(f"{label} line {line}: {exc}") from exc
    return rows


def keys(obj, fields, name):
    require(type(obj) is dict, f"{name}: expected an object")
    require(set(obj) == set(fields), f"{name}: wrong keys {sorted(set(obj) ^ set(fields))}")


def decimal(text):
    require(type(text) is str and len(text) <= 360 and re.fullmatch(
        r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]{1,3})?", text
    ), "malformed decimal string")
    return D(text)


def decode(layout, kind, value, path):
    """The committed field map is closed. '?' means required but nullable."""
    if kind.endswith("?"):
        if value is None:
            return None
        kind = kind[:-1]
    if kind in layout:
        keys(value, layout[kind], path)
        return {k: decode(layout, t, value[k], f"{path}.{k}") for k, t in layout[kind].items()}
    if kind in ("pair", "interval", "vec3", "epochs"):
        size = 2 if kind in ("pair", "interval") else 3
        require(type(value) is list and len(value) == size, f"{path}: expected {size} entries")
        subtype = {"epochs": "count", "interval": "precise"}.get(kind, "scalar")
        seq = tuple(decode(layout, subtype, x, f"{path}[{i}]") for i, x in enumerate(value))
        if kind in ("pair", "interval"):
            require(seq[0] <= seq[1], f"{path}: reversed {kind}")
        return seq
    if kind == "precise" and type(value) is str:
        return decimal(value)
    if kind in ("scalar", "precise"):
        require(type(value) in (D, int), f"{path}: expected binary64 JSON number")
        number = D.from_float(float(value))
        require(number.is_finite() and (number or not value), f"{path}: overflow/underflow")
        return number
    if kind == "count":
        require(type(value) is int and value >= 0, f"{path}: expected nonnegative integer")
    elif kind == "text":
        require(type(value) is str and value, f"{path}: empty or invalid text")
    elif kind == "bool":
        require(type(value) is bool, f"{path}: expected boolean")
    elif kind == "digest":
        require(type(value) is str and re.fullmatch("[0-9a-f]{64}", value), f"{path}: invalid SHA-256")
    else:
        raise ValueError(f"unknown schema type {kind}")
    return value


def request(policy, row, mutation):
    """Only wire inputs. Keep expected verdicts out of the solver request."""
    data = deepcopy(policy["request"])
    patch = row["case"].rsplit("-", 2)[1]
    data["patch"] = patch
    data["expected"] = {"epochs": data["epochs"].copy(), "patch": patch}
    data["face"] = ["0x1p-1"] * 3
    data["face"]["xyz".index(patch[0])] = "0x1p+0" if patch[1] == "p" else "0x0p+0"
    for field in ("velocity", "wall", "field", "normal"):
        data[field] = row[field].copy()
    case = row["case"]
    if mutation:
        case = mutation["case"]
        parent = data
        for key in mutation["path"][:-1]:
            parent = parent[key]
        parent[mutation["path"][-1]] = mutation["value"]
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return dict(case=case, input_sha256=sha(canonical.encode("ascii")), request=data)


def inputs(path):
    policy_bytes = (HERE / "policy.json").read_bytes()
    layout_bytes = (HERE / "candidate.fields.json").read_bytes()
    require(sha(policy_bytes) == POLICY_HASH, "changed policy")
    require(sha(layout_bytes) == FIELDS_HASH, "changed candidate fields")
    policy, layout = parse(policy_bytes), parse(layout_bytes)
    raw = path.read_bytes()
    require(sha(raw) == policy["incidents_sha256"], "wrong incident bytes")
    literals = records(raw, "incident")
    mutations = {m["case"]: m for m in policy["mutations"]}
    require(len(literals) == 252 and len(mutations) == 11, "wrong case inventory")
    packets = {case: request(policy, row, None) for case, row in literals.items()}
    for case, mutation in mutations.items():
        packets[case] = request(policy, literals[mutation["base"]], mutation)
    require(len(packets) == 263, "overlapping names")
    return policy, layout, literals, mutations, packets


def vector(values):
    return tuple(D.from_float(float.fromhex(x)) for x in values)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def times(s, v):
    return tuple(s * x for x in v)


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def cross(a, b):
    x, y, z = a
    u, v, w = b
    return y*w - z*v, z*u - x*w, x*v - y*u


class Incident:
    def __init__(self, row):
        self.family, self.patch, boost = row["case"].rsplit("-", 2)
        self.boost = int(boost)
        self.n, self.w, self.b0 = map(vector, (row["normal"], row["wall"], row["field"]))
        self.velocity = sub(vector(row["velocity"]), self.w)
        self.a = dot(self.velocity, self.n)
        self.vt = sub(self.velocity, times(self.a, self.n))
        self.b = dot(self.b0, self.b0)
        self.m = self.b / 2
        self.g = D(5) / 3
        self.cf = (self.g + self.b).sqrt()
        self.V = max(self.cf, abs(self.a))
        self.P = 1 + self.m
        self.B = self.P.sqrt()
        self.branch = row["branch"]

    def fan_integral(self, t):
        # Direct W2 antiderivative. There is no root solve in this reducer.
        if not self.b:
            return 3 * self.cf * (1 - t)
        return 2 * (self.cf**3 - (self.g + self.b*t).sqrt()**3) / self.b

    def curve(self, u):
        """Return density, thermal pressure, total pressure, wave speed as a function of t or x."""
        if self.branch == "contact":
            return D(1), D(1), self.P, D(0)
        if self.branch == "fan":
            return u**3, u**5, u**5 + self.m*u**6, -self.fan_integral(u)
        # Eliminate a^2 in 2J = (3-h)(1+h)a^2 - h^2[5+(6+h)m] from W4.
        # Evaluate directly in x. Never round r or h back to binary64.
        h = 3*u / (1+u)
        jump = u * (5 + (6+h)*self.m)
        speed = (jump * 3*u / (1+4*u)).sqrt()
        total = self.P + jump
        return 1+h, total-self.m*(1+h)**2, total, speed


class Audit:
    """Record absolute and incident-scaled infinity errors, including failures."""
    def __init__(self):
        self.metrics = {}
        self.failed = []

    def check(self, name, ok):
        if not ok:
            self.failed.append(name)

    def compare(self, name, got, expected, scale, limit=ALGEBRA):
        if isinstance(expected, tuple):
            require(len(got) == len(expected), f"wrong dimension for {name}")
            error = max(abs(a - b) for a, b in zip(got, expected))
        else:
            error = abs(got - expected)
        require(name not in self.metrics and scale > 0, f"invalid metric {name}")
        self.metrics[name] = dict(absolute=error, scaled=error/scale, limit=limit)
        if limit is not None:
            self.check(name, error <= limit * scale)


def check_reference(audit, q, row, policy):
    """Check independent decimal evidence, including physically opposite edge signs."""
    positive = q.branch not in policy["rejections"]
    fields = ["case", "branch", "a", "vacuum", "threshold_distance"]
    if positive:
        fields.extend(("rho", "p", "traction"))
    keys(row, fields, "reference")
    require(row["branch"] == q.branch, "reference branch")
    ref = {k: decimal(row[k]) for k in fields[2:]}
    require(ref["a"] == q.a, "reference did not use literal wall-relative speed")
    ivac = q.fan_integral(D(0))
    delta = ref["threshold_distance"]
    audit.compare("reference.vacuum", ref["vacuum"], ivac, q.cf, REFERENCE)
    audit.compare("reference.delta", delta, q.a + ivac, q.cf, REFERENCE)
    # Internal precision of the supplied 145-digit scalar output.
    require(abs(delta - (q.a + ref["vacuum"])) <= D("1e-85"), "inconsistent reference delta")
    if q.branch == "threshold":
        sign = policy["edge_signs"][q.family][q.patch][q.boost]
        require(abs(delta) <= D("1e-14") * q.cf, "edge fixture outside its reviewed range")
        require((delta > 0 and q.a + ivac > 0) if sign == "+" else
                (delta < 0 and q.a + ivac < 0), "wrong physical side of edge")
    elif q.branch == "vacuum":
        require(delta < 0 and q.a + ivac < 0, "missing vacuum gap")
    else:
        require(delta > 0 and q.a + ivac > 0, "nonpositive reference branch")
        r, p = ref["rho"], ref["p"]
        require(r > 0 and p > 0 and ref["traction"] > 0, "inadmissible reference")
        if q.branch == "shock":
            require(q.a > 0 and 1 < r < 4, "shock domain")
            coord = (r - 1) / (4 - r)
        elif q.branch == "fan":
            require(q.a < 0 and 0 < r < 1, "fan domain")
            coord = (p / r).sqrt()
        else:
            require(q.a == 0 and r == p == 1, "contact changed")
            coord = D(1)
        ref["coordinate"] = coord
        rho, thermal, total, speed = q.curve(coord)
        audit.compare("reference.density", r, rho, D(1), STATE)
        audit.compare("reference.thermal", p, thermal, q.P, REFERENCE)
        audit.compare("reference.traction", ref["traction"], total, q.P, REFERENCE)
        audit.compare("reference.velocity", speed, q.a, q.cf, REFERENCE)
    return ref


def probe_verdict(audit, q, probe, ref):
    if q.a >= 0:
        require(probe is None, "unexpected vacuum probe")
        return None
    require(probe is not None, "missing receding probe")
    lo, hi = probe["vacuum"]
    actual = q.fan_integral(D(0))
    require(0 < lo <= actual <= hi and lo <= ref["vacuum"] <= hi, "vacuum enclosure")
    audit.compare("probe.a", probe["a"], q.a, q.V)
    audit.compare("probe.width", hi, lo, q.V, None)
    # The sign has to survive the solve tolerance, not only the high-precision
    # mathematical sign. Cover both the literal subtraction and reported a.
    lower = lo + min(q.a, probe["a"]) - ALGEBRA*q.V
    upper = hi + max(q.a, probe["a"]) + ALGEBRA*q.V
    if upper < 0:
        return "vacuum"
    if lower <= 0:
        return "threshold"
    return None


def check_rejection(audit, row, reason, stage):
    reject = row["rejection"]
    require(row["solution"] is None and reject is not None, "expected rejection without exchange")
    audit.check("typed_rejection", (reject["reason"], reject["stage"]) == (reason, stage))
    for label in ("state", "ledgers"):
        audit.check(f"rollback.{label}", reject[label+"_before"] == reject[label+"_after"])
    audit.check("reject.bisections", reject["bisections"] == 0)
    # The MAX control can hit nonrepresentable compression before exhaustion.
    audit.check("reject.expansions", reject["expansions"] <= (128 if stage == "shock-bracket" else 0))


def check_raw(audit, q, raw):
    """Mirror comparators only. No raw pressure feeds the physical checks."""
    require(raw is not None, "missing B10 comparators")
    speed = abs(q.a) + q.cf
    density = 1 + q.a/speed
    traction = q.P + q.a*(q.a + speed)
    # Symmetric HLL and the collapsed Bn=0 HLLD intermediate have the same
    # density, tangential momentum, transverse field and total energy here.
    thermal = (q.g-1) * (density * (D("1.5") + q.a*q.a/2)
                         + (density-1) - q.m*(density-1)**2)
    for method in ("hll", "hlld"):
        audit.compare(f"raw.{method}.traction", raw[method+"_traction"], traction, q.P, None)
        audit.compare(f"raw.{method}.thermal", raw[method+"_p"], thermal, q.P, None)
    audit.compare("raw.signal_p", raw["signal_p"], 1 + q.a*q.a/3, q.P, None)
    audit.check("raw.fallback", raw["hlld_fallback"] == (traction <= 0 or thermal <= 0))
    if q.family == "recede":
        audit.check("raw.negative_counterexample", raw["hll_traction"] < 0 and
                    raw["hlld_traction"] < 0 and raw["hlld_fallback"])


def exact_pressure(q, point):
    """Compare outward endpoints as rationals, even for long dyadic splits."""
    m = Fraction(q.m)
    u = Fraction(point)
    if q.branch == "contact":
        return 1 + m
    if q.branch == "fan":
        return u**5 * (1 + m*u)
    return 1 + m + u * (5 + (6 + 3*u/(1+u))*m)


def check_root(audit, q, ref, solution):
    root = solution["root"]
    coord = {"fan": "t", "shock": "x", "contact": "fixed"}[q.branch]
    require(root["coordinate"] == coord, "wrong root coordinate")
    lo, hi = root["bracket"]
    point = root["point"]
    low_p, high_p = root["pressure"]
    steps, expansions = root["bisections"], root["expansions"]
    require(steps <= 256 and expansions <= 128, "iteration cap")
    require(0 <= lo <= point <= hi and lo <= ref["coordinate"] <= hi, "root coverage")
    if coord == "fixed":
        require(lo == hi == 1 and steps == expansions == 0, "contact root")
    else:
        require(steps > 0 and lo < hi <= 2**expansions, "invalid split interval")
        if coord == "t":
            require(expansions == 0 and 0 < point < 1, "fan bracket")
        else:
            require(point > 0, "zero shock root")
            if expansions:
                require(q.curve(D(2)**(expansions-1))[3] < q.a, "unnecessary doubling")
            require(q.curve(D(2)**expansions)[3] >= q.a, "incomplete doubling")
        # A true halving of [0,2^expansions] retains consecutive dyadics.
        width = Fraction(2)**(expansions - steps)
        require(Fraction(hi)-Fraction(lo) == width and
                (Fraction(lo)/width).denominator == 1, "bisection history inconsistent")
    lower, upper = q.curve(lo), q.curve(hi)
    require(lower[3] <= q.a <= upper[3], "root endpoints do not straddle wave")
    require(0 < Fraction(low_p) <= exact_pressure(q, lo) <= exact_pressure(q, hi)
            <= Fraction(high_p), "inward pressure endpoints")
    require(low_p <= ref["traction"] <= high_p and
            low_p <= solution["traction"] <= high_p, "pressure coverage")
    density, thermal, total, speed = q.curve(point)
    residual = abs(speed - q.a)
    require(residual <= root["velocity_error_bound"], "understated wave error")
    audit.compare("root.residual", residual, D(0), q.V)
    audit.compare("root.bound", root["velocity_error_bound"], D(0), q.V)
    audit.compare("root.pressure_width", high_p, low_p, q.P)
    audit.compare("root.returned_density", solution["rho"], density, D(1), STATE)
    audit.compare("root.returned_thermal", solution["p"], thermal, q.P, STATE)
    audit.compare("root.returned_traction", solution["traction"], total, q.P, STATE)
    # Check the observable state as well as the internal point. The returned
    # binary64 density need not itself be an exact transformed endpoint.
    r = solution["rho"]
    if coord == "x":
        u = (r-1)/(4-r)
    elif coord == "t":
        u = r**(D(1)/3)
    else:
        u = D(1)
    audit.compare("root.returned_velocity", q.curve(u)[3], q.a, q.V)


def shock_jumps(audit, q, s, speed):
    """Compare F-sU directly. No use of the candidate's ledger or W5 here."""
    def invariants(rho, velocity, field, p):
        vn = dot(velocity, q.n)
        magnetic = dot(field, field)/2
        total = p + magnetic
        specific = (D("1.5")*p + magnetic)/rho
        energy = rho * (specific + dot(velocity, velocity)/2)
        mass = rho * (vn-speed)
        momentum = sub(times(mass, velocity), times(-total, q.n))
        return {
            "mass": (mass, q.V),
            "momentum": (momentum, q.P),
            "energy": ((vn-speed)*energy + vn*total, q.P*q.V),
            "induction": (times(vn-speed, field), q.V*q.B),
        }

    left = invariants(D(1), q.velocity, q.b0, D(1))
    right = invariants(s["rho"], s["vt"], s["bt"], s["p"])
    for name, (value, scale) in left.items():
        audit.compare("jump."+name, right[name][0], value, scale, STATE)
    volume_difference = 1 - 1/s["rho"]
    de = (D("1.5")*s["p"] + dot(s["bt"], s["bt"])/2)/s["rho"] - (D("1.5")+q.m)
    audit.compare("W4.energy", de, (s["traction"]+q.P)*volume_difference/2, q.P, STATE)
    audit.compare("W4.momentum", q.a**2, (s["traction"]-q.P)*volume_difference, q.P, STATE)


def upward(value):
    """Least binary64 value at least as large as the independent speed."""
    nearest = float(value)
    if D.from_float(nearest) < value:
        nearest = math.nextafter(nearest, math.inf)
    require(math.isfinite(nearest), "unrepresentable CFL speed")
    return D.from_float(nearest)


def check_signals(audit, q, s, waves):
    audit.compare("state.waves", s["waves"], waves, q.V, STATE)
    if q.branch == "contact":
        audit.check("contact.zero_waves", s["waves"] == (D(0), D(0)))
        audit.check("contact.fast_speed", s["cfl"] == upward(q.cf))
    audit.check("state.cfl", s["cfl"] > 0
                and s["cfl"] >= max(map(abs, s["waves"]))
                and s["cfl"] >= upward(max(map(abs, waves))))


def check_state(audit, q, ref, s):
    require(s["branch"] == q.branch, "wrong physical branch")
    r, p, total = s["rho"], s["p"], s["traction"]
    require(min(r, p, total) > 0, "nonpositive star state")
    audit.compare("state.rho", r, ref["rho"], D(1), STATE)
    audit.compare("state.p", p, ref["p"], q.P, STATE)
    audit.compare("state.traction", total, ref["traction"], q.P, STATE)
    audit.compare("state.vt", s["vt"], q.vt, q.V, STATE)
    audit.compare("state.bt", s["bt"], times(ref["rho"], q.b0), q.B, STATE)
    audit.compare("state.frozen_field", s["bt"], times(r, q.b0), q.B, STATE)
    audit.compare("state.total", total, p + dot(s["bt"], s["bt"])/2, q.P, STATE)
    audit.check("state.normal_zero", dot(q.n, s["vt"]) == dot(q.n, s["bt"]) == 0)
    entropy = p/r**q.g
    audit.compare("state.entropy", entropy, ref["p"]/ref["rho"]**q.g, q.P, STATE)
    if q.branch == "contact":
        require(r == p == 1, "changed stationary gas")
        waves = (D(0), D(0))
    elif q.branch == "fan":
        require(r < 1 and p < 1, "fan did not expand")
        audit.compare("fan.isentrope", entropy, D(1), q.P, STATE)
        cf_star = (q.g*ref["p"]/ref["rho"] + q.b*ref["rho"]).sqrt()
        waves = (q.a-q.cf, -cf_star)
        audit.check("fan.order", s["waves"][0] < s["waves"][1] < 0)
    else:
        require(1 < r < 4 and p > 1, "shock compression domain")
        # All registered shocks are separated from the zero-strength limit.
        audit.check("shock.entropy", entropy >= 1)
        waves = (-q.a/(ref["rho"]-1),) * 2
        require(s["waves"][0] == s["waves"][1] < 0, "expected one shock entering the gas")
        shock_jumps(audit, q, s, s["waves"][0])
    check_signals(audit, q, s, waves)
    check_root(audit, q, ref, s)


def check_exchange(audit, q, request_data, s):
    for key in ("cell_id", "patch"):
        require(s[key] == request_data[key], f"wrong {key}")
    require(s["epochs"] == tuple(request_data["epochs"]), "stale exchange epochs")
    require(s["face"] == vector(request_data["face"]) and s["wall"] == q.w,
            "wrong exchange point or wall velocity")
    require(s["area"] == 1 and s["time"] == 0 and s["dt_weight"] == DT,
            "wrong quadrature metadata")

    momentum = times(s["traction"], q.n)
    for name in ("wall_flux", "lab_flux"):
        flux = s[name]
        audit.check(name+".impermeable", flux["mass"] == flux["cold"] == flux["metal"] == 0
                    and flux["induction"] == ZERO)
        audit.compare(name+".momentum", flux["momentum"], momentum, q.P)
        expected = dot(q.w, momentum) if name == "lab_flux" else D(0)
        audit.compare(name+".energy", flux["energy"], expected, q.P*q.V)
    rest, lab = s["wall_flux"], s["lab_flux"]
    audit.compare("ALE.momentum", lab["momentum"], rest["momentum"], q.P)
    audit.compare("ALE.energy", lab["energy"]-rest["energy"], dot(q.w, rest["momentum"]), q.P*q.V)
    emf = cross(s["vt"], s["bt"])
    audit.compare("ALE.normal_emf", s["normal_emf"], dot(emf, q.n), q.V*q.B)
    audit.compare("ALE.emf", sub(s["emf"], cross(q.w, s["bt"])), emf, q.V*q.B)

    impulse = times(-DT, momentum)
    arm = sub(times(D("0.5"), q.n), OFFSET)
    gas, support = s["gas"], s["support"]
    audit.compare("gas.impulse", gas["impulse"], impulse, DT*q.P)
    audit.compare("gas.torque", gas["torque"], cross(arm, impulse), DT*q.P)
    audit.compare("gas.work", gas["work"], dot(q.w, impulse), DT*q.P*q.V)
    audit.compare("budget.momentum", gas["impulse"], times(-DT, lab["momentum"]), DT*q.P)
    audit.compare("budget.energy", gas["work"], -DT*lab["energy"], DT*q.P*q.V)
    audit.compare("budget.torque", gas["torque"], cross(arm, gas["impulse"]), DT*q.P)
    audit.compare("budget.work", gas["work"], dot(q.w, gas["impulse"]), DT*q.P*q.V)
    for name in ("impulse", "torque"):
        audit.compare("support."+name, support[name], times(-1, gas[name]), DT*q.P)
    audit.compare("support.work", support["work"], -gas["work"], DT*q.P*q.V)


def local(q, vec):
    """Project onto the signed proper basis, including the second tangent's sign."""
    i = "xyz".index(q.patch[0])
    return q.n[i]*vec[i], vec[(i+1) % 3], q.n[i]*vec[(i+2) % 3]


def canonical(q, s):
    # Remove lab motion before rotating. The box-centred moment uses a
    # translated origin because the fixed offset did not rotate with the face.
    result = {k: s[k] for k in ("rho", "p", "traction", "waves", "normal_emf")}
    result["vt"] = local(q, s["vt"])
    result["bt"] = local(q, s["bt"])
    result["emf"] = local(q, sub(s["emf"], cross(q.w, s["bt"])))
    for name in ("wall_flux", "lab_flux"):
        flux = s[name]
        result[name+".momentum"] = local(q, flux["momentum"])
        shift = dot(q.w, flux["momentum"]) if name == "lab_flux" else D(0)
        result[name+".energy"] = flux["energy"] - shift
    for name in ("gas", "support"):
        ledger = s[name]
        impulse = ledger["impulse"]
        result[name+".impulse"] = local(q, impulse)
        result[name+".work"] = ledger["work"] - dot(q.w, impulse)
        result[name+".torque"] = local(q, sub(ledger["torque"], cross(impulse, OFFSET)))
    return result


def compare_pair(audit, kind, base, current, q0):
    """Compare measured candidates, with scales fixed by the unboosted row."""
    ref_q, ref_s = base
    q, s = current
    a, b = canonical(ref_q, ref_s), canonical(q, s)
    scales = dict(rho=D(1), p=q0.P, traction=q0.P, waves=q0.V, vt=q0.V,
                  bt=q0.B, normal_emf=q0.V*q0.B, emf=q0.V*q0.B)
    for name in ("wall_flux", "lab_flux"):
        scales[name+".momentum"] = q0.P
        scales[name+".energy"] = q0.P*q0.V
    for name in ("gas", "support"):
        scales[name+".impulse"] = scales[name+".torque"] = DT*q0.P
        scales[name+".work"] = DT*q0.P*q0.V
    for field in a:
        audit.compare(kind+"."+field, b[field], a[field], scales[field])
    if kind == "boost":
        # Also test the direct transformation against the unboosted exchange.
        for name in ("gas", "support"):
            audit.compare(f"boost.{name}.lab_work", s[name]["work"] - ref_s[name]["work"],
                          dot(q.w, ref_s[name]["impulse"]), DT*q0.P*q0.V)
            audit.compare(f"boost.{name}.lab_torque", s[name]["torque"], ref_s[name]["torque"], DT*q0.P)
        audit.compare("boost.lab_emf", sub(s["emf"], ref_s["emf"]), cross(q.w, ref_s["bt"]), q0.V*q0.B)
        audit.compare("boost.lab_energy", s["lab_flux"]["energy"] - ref_s["lab_flux"]["energy"],
                      dot(q.w, ref_s["lab_flux"]["momentum"]), q0.P*q0.V)


def check_case(audit, candidate, packet, mutation, literal, reference, policy, result):
    require(candidate["input_sha256"] == packet["input_sha256"], "wrong input digest")
    if mutation:
        result["expected"] = mutation["reason"]
        require(candidate["raw"] is None and candidate["probe"] is None, "invalid mutation data")
        check_rejection(audit, candidate, mutation["reason"], mutation["stage"])
        return None

    q = Incident(literal)
    result["expected"] = q.branch
    ref = check_reference(audit, q, reference, policy)
    result["threshold_distance"] = ref["threshold_distance"]
    result["threshold_sign"] = "+" if ref["threshold_distance"] > 0 else "-"
    result["physical_side"] = "vacuum" if ref["threshold_distance"] <= 0 else "positive"
    if result["physical_side"] == "vacuum":
        result["mathematical_traction"] = D(0)
    check_raw(audit, q, candidate["raw"])
    verdict = probe_verdict(audit, q, candidate["probe"], ref)
    expected = q.branch if q.branch in policy["rejections"] else None
    require(verdict == expected, "inconsistent vacuum decision at solve tolerance")
    if verdict:
        check_rejection(audit, candidate, *policy["rejections"][verdict])
        return None

    s = candidate["solution"]
    require(candidate["rejection"] is None and s is not None, "expected positive solution")
    check_state(audit, q, ref, s)
    check_exchange(audit, q, packet["request"], s)
    return q, s


def inventory(rows, expected, label):
    missing = sorted(set(expected)-set(rows))
    extra = sorted(set(rows)-set(expected))
    require(not missing and not extra, f"{label}: missing {missing}, unexpected {extra}")


def reduce_packet(args, policy, layout, literals, mutations, packets):
    raw_refs, raw_candidates = args.references.read_bytes(), args.candidates.read_bytes()
    require(sha(raw_refs) == args.references_sha256, "reference archive digest mismatch")
    refs = records(raw_refs, "references")
    candidates = records(raw_candidates, "candidates")
    inventory(refs, literals, "references")
    inventory(candidates, packets, "candidates")
    audits = {case: Audit() for case in packets}
    results, solutions = {}, {}
    for case, packet in packets.items():
        audit = audits[case]
        result = results[case] = dict(metrics=audit.metrics, failures=audit.failed)
        try:
            row = decode(layout, "row", candidates[case], case)
            require(row["schema"] == policy["schema"], "wrong schema")
            require(row["binary_sha256"] == args.binary_sha256, "wrong executable")
            solution = check_case(audit, row, packet, mutations.get(case),
                                  literals.get(case), refs.get(case), policy, result)
            if solution:
                solutions[case] = solution
        except (ValueError, ArithmeticError) as exc:
            audit.failed.append(str(exc))

    pairs = {"rotation": 0, "boost": 0}
    for case, (q, s) in solutions.items():
        rest = f"{q.family}-{q.patch}-0"
        anchors = {}
        if q.patch != "xp":
            anchors["rotation"] = f"{q.family}-xp-{q.boost}"
        if q.boost:
            anchors["boost"] = rest
        for kind, anchor in anchors.items():
            if anchor not in solutions or rest not in solutions:
                audits[case].failed.append(f"missing {kind} control")
                continue
            compare_pair(audits[case], kind, solutions[anchor], (q, s), solutions[rest][0])
            pairs[kind] += 1

    worst = {}
    for case, audit in audits.items():
        for name, metric in audit.metrics.items():
            if name not in worst or metric["scaled"] > worst[name]["scaled"]:
                worst[name] = dict(case=case, **metric)
    failed = [case for case, audit in audits.items() if audit.failed]
    passed = not failed and len(solutions) == 180 and pairs == {"rotation": 150, "boost": 120}
    return dict(schema=policy["schema"], passed=passed, failed_cases=failed,
                counts=dict(references=len(refs), candidates=len(candidates),
                            positive_solutions=len(solutions), **pairs),
                hashes=dict(incidents=policy["incidents_sha256"], policy=POLICY_HASH,
                            expected_reference_source=policy["reference_py_sha256"],
                            fields=FIELDS_HASH, references=sha(raw_refs), candidates=sha(raw_candidates),
                            binary=args.binary_sha256, reducer=sha(Path(__file__).read_bytes())),
                worst_scaled=worst, cases=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--incidents", type=Path, default=HERE / "incidents.jsonl")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("requests", help="serialize requests only, without expected verdicts")
    check = commands.add_parser("check", help="reduce one complete comparison archive")
    check.add_argument("--references", type=Path, required=True)
    check.add_argument("--references-sha256", required=True)
    check.add_argument("--candidates", type=Path, required=True)
    check.add_argument("--binary-sha256", required=True)
    args = parser.parse_args()
    policy, layout, literals, mutations, packets = inputs(args.incidents)
    if args.command == "requests":
        for packet in packets.values():
            print(json.dumps(packet, sort_keys=True, separators=(",", ":")))
        return 0
    with localcontext() as ctx:
        ctx.prec = 400
        report = reduce_packet(args, policy, layout, literals, mutations, packets)
    print(json.dumps(report, sort_keys=True, separators=(",", ":"), default=str))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, ArithmeticError, OSError) as exc:
        print(f"Invalid B-WALL evidence: {exc}", file=sys.stderr)
        sys.exit(2)
