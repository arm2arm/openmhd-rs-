"""Future REANA reducer for raw O7a candidate records. Does not implement deposition."""

import json
from fractions import Fraction as Q
from pathlib import Path
from sys import argv

from oracle import XYZ, canonical, dyadic, load, require, run


def triple(bits, exact, bound, *, positive=False, nonnegative=False):
    """Check both the reported point and the entire outward enclosure."""
    lo, point, hi = map(dyadic, array(bits, 3))
    require(lo <= point <= hi and lo <= exact <= hi, "missing point or reference")
    require(not positive or lo > 0, "uncertified positivity")
    require(not nonnegative or lo >= 0, "uncertified nonnegativity")
    error = max(exact-lo, hi-exact)
    require(error <= bound, "tolerance exceeded or unresolved")
    return error


def array(xs, size):
    require(type(xs) is list and len(xs) == size, "wrong array size")
    return xs


def indices(actual, expected):
    """Keep JSON booleans and floating values distinct from integer indices."""
    return (type(actual) is list and actual == list(expected)
            and all(type(i) is int or i is None for i in actual))


def check_kernel(data, observed, tol, scales):
    require(observed["support"] is data["support"], "wrong support branch")
    coordinate_error = triple(observed["r"], data["r"], tol)
    lo, _, hi = map(dyadic, observed["r"])
    if data["support"]:
        require(-2 < lo <= hi < 2, "uncertain interior abscissa")
    else:
        require(hi <= -2 or lo >= 2, "uncertain exterior abscissa")
    values = array(observed["triple"], 3)
    return {"r": coordinate_error, "triple": [
        triple(values[j], data["triple"][j], tol*scales[j], nonnegative=j == 0) for j in XYZ]}


def check_pair(left, right):
    """Cross-workflow check. No candidate rerun at the reflected point or shared plane."""
    a, b = load(left["id"]), load(right["id"])
    config, case = a
    check(left)
    check(right)
    if case["kind"] == b[1]["kind"] == "hermite":
        require(case["index"] == b[1]["index"] and case["element"] != b[1]["element"],
                "expected both sides of a shared plane")
        gaps = []
        for lrow, rrow in zip(left["data"]["value_jacobian"], right["data"]["value_jacobian"]):
            for x, y in zip(lrow, rrow):
                gap = max(abs(dyadic(x[i])-dyadic(y[j])) for i in (0, 2) for j in (0, 2))
                require(gap <= Q(config["tolerance"]), "C1 unresolved")
                gaps.append(gap)
        return {"left": left["id"], "right": right["id"], "C1_errors": gaps}
    require(case["kind"] == b[1]["kind"] == "kernel", "expected kernel pair")
    require(dyadic(case["r"]) == -dyadic(b[1]["r"]), "not a reflected pair")
    bounds = []
    for j in XYZ:
        x = tuple(map(dyadic, left["data"]["triple"][j]))
        y = tuple(map(dyadic, right["data"]["triple"][j]))
        sign = -1 if j == 1 else 1
        e = max(abs(p - sign*q) for p in (x[0], x[2]) for q in (y[0], y[2]))
        require(e <= Q(config["tolerance"])*config["kernel_scales"][j], "parity unresolved")
        bounds.append(e)
    return {"left": left["id"], "right": right["id"], "parity_errors": bounds}


def check_deposit(data, observed, tol, algebra):
    require(indices(observed["node"], data["node"]) and observed["raw"] is True,
            "wrong location or missing pre-zero observation")
    errors = {}
    D = data["D"]
    words = array(observed["words"], len(data["words"]))
    for obs, ref in zip(words, data["words"]):
        require(indices(obs["key"], ref["key"]) and indices(obs["partners"], ref["partners"]),
                "incomplete, unsorted or incorrectly paired reflection words")
        for field in ("r", "beta", "v"):
            for interval, exact in zip(array(obs[field], 3), ref[field]):
                err = triple(interval, exact, tol if field == "beta" else algebra,
                             nonnegative=field == "beta")
                if field == "r":
                    require(-2 < dyadic(interval[0]) <= dyadic(interval[2]) < 2,
                            "unresolved included word")
                errors[field] = max(errors.get(field, 0), err)
        err = triple(obs["w"], ref["w"], algebra*D, nonnegative=True)
        errors["weight_over_D"] = max(errors.get("weight_over_D", 0), err/D)
    errors["D_abs"] = triple(observed["D"], D, tol*D, positive=True)
    errors["D_relative"] = errors["D_abs"]/D
    for field in ("N", "S", "u_relative", "anchor_lab", "W_lab"):
        values = array(observed[field], 3)
        errors[field] = []
        for j in XYZ:
            scale = {"N": data["S"][j], "S": data["S"][j],
                     "u_relative": data["S"][j]/D}.get(field, 1)
            limit = tol if field == "N" and j in data["walls"] else algebra
            err = triple(values[j], data[field][j], limit*scale, nonnegative=field == "S")
            errors[field].append(err)
    errors["normal_over_S"] = [errors["N"][j]/data["S"][j] for j in data["walls"]]
    return errors


def check_jets(data, observed, tol):
    errors = []
    for obs, ref in zip(array(observed["jets"], 24), data["jets"]):
        require(type(obs["component"]) is int and obs["component"] == ref["component"]
                and indices(obs["alpha"], ref["alpha"]) and indices(obs["odd_walls"], ref["odd_walls"]),
                "wrong combined jet parity")
        errors.append(triple(obs["value"], ref["value"], tol))
        if ref["odd_walls"]:
            require(dyadic(obs["value"][1]) == 0, "missing exact odd boundary zero")
    return {"jets": errors}


def check(observation):
    """A single initial-phase measurement or a typed rejection, never a production verdict."""
    name = observation["id"]
    config, case = load(name)
    ref = run(name)
    require(all(observation[k] == ref[k] for k in ("case_sha256", "registration_sha256", "outcome")),
            "input identity or decision mismatch")
    obs, data = observation["data"], ref["data"]
    tol = Q(config["tolerance"])
    algebra = Q(config["algebra_tolerance"])
    kind = case["kind"]
    if kind == "kernel":
        errors = check_kernel(data, obs, tol, config["kernel_scales"])
    elif kind == "deposit":
        errors = check_deposit(data, obs, tol, algebra)
    elif kind == "jets":
        errors = check_jets(data, obs, tol)
    elif kind == "hermite":
        require(indices(obs["element"], data["element"]), "wrong element")
        errors = {"value_jacobian": [
            [triple(interval, exact, tol) for interval, exact in zip(array(actual, 4), target)]
            for actual, target in zip(array(obs["value_jacobian"], 3), data["value_jacobian"])]}
    elif kind in ("support-interval", "root-failure", "real-owner", "cache"):
        require(obs == {"committed": False, "reason": data.get("reason", ref["outcome"])}
                and obs["committed"] is False,
                "expected typed rejection with no committed grid")
        errors = {}
    else:
        raise ValueError("use the separate oracle control or whole-grid review for " + kind)
    return {"id": name, "outcome": ref["outcome"], "enclosed_errors": errors}


if __name__ == "__main__":
    require(len(argv) in (2, 3), "one observation or a reflected kernel or C1 pair")
    rows = [json.loads(Path(p).read_bytes()) for p in argv[1:]]
    print(canonical(check(*rows) if len(rows) == 1 else check_pair(*rows)), end="")
