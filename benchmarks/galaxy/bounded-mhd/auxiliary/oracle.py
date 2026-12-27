"""Exact O7a reference. Evaluate a single registered case on REANA only."""

import json
from fractions import Fraction as Q
from hashlib import sha256
from itertools import permutations, product
from math import prod
from pathlib import Path
from sys import argv

PACKET = Path(__file__).resolve().parent / "v1"
XYZ = range(3)
HALF_MIN_SUBNORMAL = Q(1, 2**1075)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def dyadic(s):
    """The wire format records canonical binary64 inputs, including subnormals."""
    value = float.fromhex(s)
    require(value.hex() == s, "noncanonical binary64")
    return Q(value)


def vector(items):
    return tuple(map(dyadic, items))


def canonical(obj):
    return json.dumps(obj, default=str, sort_keys=True, separators=(",", ":")) + "\n"


def seal(obj):
    return sha256(canonical(obj).encode()).hexdigest()


def row(filename, name):
    lines = (PACKET / filename).read_bytes().splitlines(keepends=True)
    matches = [line for line in lines if json.loads(line)["id"] == name]
    require(len(matches) == 1, f"expected one {filename} row for {name}")
    return json.loads(matches[0]), sha256(matches[0]).hexdigest()


def load(name):
    config = json.loads((PACKET / "registration.json").read_bytes())
    jobs = json.loads((PACKET / "plan.json").read_bytes())["jobs"]
    case, fingerprint = row("cases.jsonl", name)
    require([j["case_sha256"] for j in jobs if j["case"] == name] == [fingerprint],
            "missing, duplicate or unsealed case")
    return config, case


def spline(r):
    """Four unit boxes convolved by inclusion-exclusion on the translated simplex."""
    u = [max(Q(0), r + 2 - j) for j in range(5)]
    coefficients = (1, -4, 6, -4, 1)
    return tuple(sum(c * x**p for c, x in zip(coefficients, u)) / factorial
                 for p, factorial in ((3, 6), (2, 2), (1, 1)))


def coordinate(spec, case):
    h = dyadic(spec["L"][0]) / case["n"]
    q = dyadic(case["a"][0]) + case["node_x"] * h
    r = dyadic(case["r"])
    require((q - dyadic(case["z"])) / h == r, "anchored probe abscissa")
    return r


def kernel(spec, case):
    r = coordinate(spec, case)
    b, d, dd = spline(r)
    require(spline(-r) == (b, -d, dd), "derivative parity")
    require((b > 0) == case["support"] == (abs(r) < 2) and b >= 0, "support")
    if "delta" in case:
        a0, a1, a2 = map(Q, case["base"])
        a3, t = case["third"], dyadic(case["delta"])
        literal = (a0 + a1*t + a2*t*t/2 + a3*t**3/6,
                   a1 + a2*t + a3*t*t/2, a2 + a3*t)
        require(literal == (b, d, dd), "literal one-sided Taylor data")
    else:
        require(b == Q(case["beta"]), "manual probe")
    return {"r": r, "triple": [b, d, dd], "support": b > 0}


def axis_images(k, n, t, box):
    """Normalize once. Scan a fixed oversized box without using the O7 endpoint bounds."""
    for m in range(box[0], box[1] + 1):
        for sign in (-1, 1):
            r = k - n * (2*m + sign*t)
            if abs(r) < 2:
                yield m, sign, r, spline(r)[0]


def enumerate_words(spec, case, n, node):
    a, widths = vector(case["a"]), vector(spec["L"])
    rows = []
    for owner in case["owners"]:
        y, v = vector(owner["y"]), vector(owner["v_minus_W"])
        t = [(y[j] - a[j]) / widths[j] for j in XYZ]
        on_plane = owner["id"] in case.get("algebra_planes", [])
        require(all(0 <= x <= 1 for x in t) and on_plane == any(x in (0, 1) for x in t),
                "owner chart or plane policy")
        axes = [axis_images(node[j], n, t[j], spec["image_box"]) for j in XYZ]
        for triple in product(*axes):
            m, s, r, beta = zip(*triple)
            weight = dyadic(owner["volume"]) * prod(beta)
            require(weight > 0, "positive word")
            rows.append({"key": [owner["id"], *m, *s], "r": r, "beta": beta,
                         "w": weight, "v": tuple(s[j] * v[j] for j in XYZ)})
    return sorted(rows, key=lambda x: x["key"])


def reflect(key, j, upper):
    other = list(key)
    other[1+j] = int(upper) - key[1+j]
    other[4+j] *= -1
    return tuple(other)


def pairs(rows, walls, n, node):
    indices = {tuple(x["key"]): i for i, x in enumerate(rows)}
    require(len(indices) == len(rows), "duplicated owner or word")
    for x in rows:
        key = x["key"]
        x["partners"] = [None]*3
        for j in walls:
            partner = reflect(key, j, node[j] == n)
            i = indices[partner]
            y = rows[i]
            require(x["w"] == y["w"], "wall weight mismatch")
            for k in XYZ:
                sign = -1 if j == k else 1
                require(x["r"][k] == sign*y["r"][k] and x["v"][k] == sign*y["v"][k],
                        "wall geometry or velocity mismatch")
            require(reflect(partner, j, node[j] == n) == tuple(key), "wall involution")
            x["partners"][j] = i
        # Check the orbit in every order, including all six at a corner.
        endpoints = set()
        for order in permutations(walls):
            final = tuple(key)
            for j in order:
                final = reflect(final, j, node[j] == n)
                require(final in indices, "missing composed partner")
            endpoints.add(final)
        require(len(endpoints) == 1, "wall compositions disagree")


def chart(spec, case):
    boost = vector(case["boost"]) if "boost" in case else (0, 0, 0)
    t, t0 = dyadic(spec["time"]), dyadic(spec["t0"])
    w, origin, anchor = map(vector, (spec["W"], spec["X0"], case["a"]))
    return {"W_lab": [w[j] + boost[j] for j in XYZ],
            "anchor_lab": [origin[j] + w[j]*(t-t0) + boost[j]*t + anchor[j] for j in XYZ]}


def deposit(spec, case):
    n, node = case["n"], case["node"]
    rows = enumerate_words(spec, case, n, node)
    words, fingerprint = row("words.jsonl", case["id"])
    require(fingerprint == case["words_sha256"] and words["keys"] == [x["key"] for x in rows],
            "literal all-word mismatch")
    walls = [j for j in XYZ if node[j] in (0, n)]
    pairs(rows, walls, n, node)
    D = sum(x["w"] for x in rows)
    N = [sum(x["w"]*x["v"][j] for x in rows) for j in XYZ]
    S = [sum(x["w"]*abs(x["v"][j]) for x in rows) for j in XYZ]
    require(D > 0 and all(N[j] == 0 and S[j] > 0 for j in walls), "raw wall cancellation")
    if n == 1:
        # A second sum over owners using the closed-form paired 1D endpoint polynomial.
        total = Q(0)
        for o in case["owners"]:
            distances = []
            for k, y, a, L in zip(node, vector(o["y"]), vector(case["a"]), vector(spec["L"])):
                distances.append(abs(k - (y-a)/L))
            total += dyadic(o["volume"]) * prod(Q(4, 3) - 2*t*t + 4*t**3/3 for t in distances)
            if o["id"] not in case.get("algebra_planes", []):
                require(D >= dyadic(o["volume"])/216, "root direct-word lower bound")
        require(total == D, "independent endpoint sum")
    return dict(words=rows, D=D, N=N, S=S, u_relative=[f/D for f in N],
                walls=walls, node=node, **chart(spec, case))


def jets(spec, case):
    """Separable difference factors on the three-node axis, no folded-index routine."""
    data = spec["jet_axes"]
    node = case["node"]
    out = []
    for component in XYZ:
        for alpha in product((0, 1), repeat=3):
            value = Q(data["amplitude"][component])
            odd = []
            for j, L in enumerate(vector(spec["L"])):
                normal = component == j
                if node[j] in (0, 2) and normal != bool(alpha[j]):
                    odd.append(j)
                if alpha[j]:
                    slopes = (1, 0, -1) if normal else (0, 1, 0)
                    value *= slopes[node[j]] * 2 / L
                else:
                    value *= data["normal" if normal else "tangential"][node[j]]
            require(not odd or value == 0, "jet parity")
            out.append(dict(component=component, alpha=alpha, odd_walls=odd, value=value))
    return {"jets": out}


def root_failure(spec, case):
    rows = enumerate_words(spec, case, 1, case["node"])
    D = sum((x["w"] for x in rows), Q(0))
    if "D_injected" in case:
        lo, hi = vector(case["D_injected"])
        require(lo <= 0 < D <= hi, "unresolved root positivity injection")
        reason = "unresolved"
    elif not rows:
        reason = "empty"
    else:
        require(0 < D < HALF_MIN_SUBNORMAL, "root underflow witness")
        reason = "underflow"
    require(case["reason"] == reason, "wrong reason")
    return {"D": D, "reason": reason}


def hermite(spec, case):
    """Closed polynomials of the factorized jet fixture, in grid-index units."""
    at = vector(case["index"])
    result = []
    for c, amplitude in enumerate(spec["jet_axes"]["amplitude"]):
        values, slopes = [], []
        for j, L in enumerate(vector(spec["L"])):
            right = case["element"][j] == 1
            t = 2 - at[j] if right else at[j]
            require(0 <= t <= 1, "sample outside element")
            if j == c:
                f = t + t**2 - t**3
                df = (1 + 2*t - 3*t**2) * (-1 if right else 1)
            else:
                f = 1 + 2*t**2 - t**3
                f = 4 - f if right else f
                df = 4*t - 3*t**2
            values.append(f)
            slopes.append(2*df/L)
        gradient = [amplitude*slopes[j]*prod(values[k] for k in XYZ if k != j) for j in XYZ]
        result.append([amplitude*prod(values), *gradient])
    return {"value_jacobian": result, "element": case["element"]}


def covered(spec, case):
    """Tensor product of odd grid indices. Verify 1D factors before expanding the grid."""
    n = case["n"]
    factors = []
    for k in range(n + 1):
        images = [w for i in case["axis_indices"] for w in
                  axis_images(k, n, Q(i, n), spec["image_box"])]
        factor = sum(w[3] for w in images)
        require(factor == Q(2 if k % 2 else 1, 3), "odd lattice sum")
        require(sum(w[1]*w[3] for w in images) == (0 if k in (0, n) else factor),
                "odd lattice parity")
        factors.append(factor)
    return {"active": n, "D_axis": factors, "D_min": dyadic(case["volume"])*min(factors)**3,
            "nodes": (n+1)**3}


def fallback(spec, case):
    history, levels = [], []
    for n in (4, 2, 1):
        nodes = []
        for k in product(range(n+1), repeat=3):
            words = enumerate_words(spec, case, n, k)
            nodes.append(dict(node=k, D=sum((w["w"] for w in words), Q(0)),
                              word_hash=seal(words)))
        smallest = min(node["D"] for node in nodes)
        reason = "empty" if not smallest else (
            "underflow" if smallest < HALF_MIN_SUBNORMAL else "positive")
        history.append([n, reason])
        levels.append(dict(n=n, nodes=nodes))
        if reason == "positive":
            break
    require(history == case["history"], "whole-grid branch")
    return dict(active=history[-1][0], history=history, levels=levels)


def cache_key(spec, case):
    key = {k: spec[k] for k in (
        "profile", "kernel", "qr", "images", "root_policy", "jet_policy", "geometry_epoch",
        "state_epoch", "source_epoch", "source_sha256", "time", "stage")}
    key.update(anchor=case["a"], requested=case["n"], active=1,
               sorted_owner_map_sha256=seal(sorted(case["owners"], key=lambda o: o["id"])),
               chart_sha256=seal({k: spec[k] for k in ("X0", "t0", "W", "L")} | {"a": case["a"]}))
    return key


def mutant(spec, case):
    """Supply a specific bad observation and require a distinguishing witness."""
    _, parent = load(case["parent"])
    defect = case["defect"]
    if parent["kind"] == "jets":
        c = 0 if defect == "zero-normal-derivative" else 1
        target = next(x for x in jets(spec, parent)["jets"]
                      if x["component"] == c and x["alpha"] == (1, 0, 0))
        invalid = 0 if c == 0 else 1
        require(target["value"] != invalid and bool(target["odd_walls"]) == bool(c),
                "derivative mutant indistinguishable")
        return {"expected": target, "invalid_value": invalid}
    truth = deposit(spec, parent)
    words = truth["words"]
    if defect == "signed-denominator":
        wrong = sum(x["w"] * x["key"][4] for x in words)
        require(wrong == 0 < truth["D"], "signed D mutant")
        return {"expected_D": truth["D"], "invalid_D": wrong}
    if defect == "nearest-layer-only":
        bad = [x for x in words if x["key"][1:4] == [0, 0, 0]]
    elif defect == "merge-coincident":
        bad = list({x["r"]: x for x in words}.values())
    elif defect == "omit-first":
        bad = words[1:]
    elif defect == "repeat-first":
        bad = [words[0], *words]
    elif defect == "wrap-upper":
        bad = enumerate_words(spec, parent, 1, (0, 0, 0))
    else:
        raise ValueError(defect)
    invalid = [x["key"] for x in bad]
    require(invalid != [x["key"] for x in words], "undetected word mutant")
    return {"invalid_keys": invalid, "expected_words_sha256": parent["words_sha256"]}


def uncertain_bound(spec, case):
    _, parent = load(case["parent"])
    field = case["field"]
    if field == "beta":
        exact, scale = kernel(spec, parent)["triple"][0], 1
    else:
        obs = deposit(spec, parent)
        exact, scale = (obs["D"], obs["D"]) if field == "D" else (obs["N"][0], obs["S"][0])
    lo, point, hi = vector(case["interval"])
    require(lo <= point == exact <= hi, "bound mutant must have a correct point")
    require((field == "beta" and lo < 0) or hi-exact > Q(spec["tolerance"])*scale,
            "bound mutant must violate certification")
    return {"field": field, "exact": exact, "scale": scale, "invalid_interval": case["interval"]}


def reference(spec, case):
    kind = case["kind"]
    if kind == "kernel":
        return "value", kernel(spec, case)
    if kind == "deposit":
        return "value", deposit(spec, case)
    if kind == "jets":
        return "value", jets(spec, case)
    if kind == "hermite":
        return "value", hermite(spec, case)
    if kind == "signed-cubic":
        b, wrong = spline(coordinate(spec, case))[0], Q(case["beta"])
        require(abs(b-wrong) > Q(spec["tolerance"]), "signed-cubic mutant")
        return "reject-mutant", {"expected_beta": b, "invalid_beta": wrong}
    if kind == "mutation":
        return "reject-mutant", mutant(spec, case)
    if kind == "bound":
        return "reject-mutant", uncertain_bound(spec, case)
    if kind == "support-interval":
        lo, hi = vector(case["r"])
        require(lo < -2 < hi or lo < 2 < hi, "not a straddling support test")
        return "AuxiliaryImageBoundaryUnresolved", {"r": [lo, hi]}
    if kind == "root-failure":
        return "AuxiliarySupportUnresolved", root_failure(spec, case)
    if kind == "real-owner":
        require(case["a"][0] == case["owners"][0]["y"][0], "plane negative control")
        return "reject-plane", {}
    if kind == "covered":
        return "requested-grid", covered(spec, case)
    if kind == "fallback":
        result = fallback(spec, case)
        result["cache"] = cache_key(spec, case)
        if case["mode"] == "physical":
            require(result["active"] != case["n"], "coarsening not exercised")
            return "reject-coarsening", result
        if case["mode"] == "restart":
            require(seal(result) == seal(dict(fallback(spec, json.loads(canonical(case))),
                                               cache=cache_key(spec, case))), "restart hash")
            return "rebuild-identical", result
        return "rebuilt", result
    if kind == "cache":
        _, base = load("fallback-algebra")
        key = cache_key(spec, base)
        changed = key | {case["field"]: case["replacement"]}
        require(key != changed, "cache mutant")
        return "reject-cache", {"valid": key, "invalid": changed}
    raise ValueError(kind)


def run(name):
    spec, case = load(name)
    decision, data = reference(spec, case)
    require(case["expect"] == decision, "wrong reference outcome")
    return dict(id=name, case_sha256=seal(case),
                registration_sha256=sha256((PACKET/"registration.json").read_bytes()).hexdigest(),
                scope="exact reference only", outcome=decision, data=data)


if __name__ == "__main__":
    require(len(argv) == 2, "one case ID required")
    print(canonical(run(argv[1])), end="")
