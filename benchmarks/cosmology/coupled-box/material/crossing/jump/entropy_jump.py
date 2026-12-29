"""Necessary density–pressure–entropy consistency for separated γ=5/3 flanks."""
import math


GUARD = 1+1e-12


def require(ok, label):
    if not ok:
        raise ValueError(label)


def interval(pair, signed=False):
    require(isinstance(pair, (list, tuple)) and len(pair) == 2, "expected interval")
    require(all(type(x) in (float, int) and math.isfinite(x) for x in pair)
            and pair[0] <= pair[1] and (signed or pair[0] > 0), "invalid interval")
    return list(pair)


def overlaps(a, b):
    return max(a[0], b[0]) <= min(a[1], b[1])*GUARD


def ratio(a, b):
    return interval([a[0]/b[1], a[1]/b[0]])


def inputs(jump):
    """Check original signs, ranges and verdict before interpreting any disagreement."""
    require(isinstance(jump, dict) and jump["reason"] in ("possible", "incompatible_jump"),
            "requires a separated jump candidate")
    d, u = {}, {}
    for key in ("rho", "p", "k", "q"):
        d[key] = interval(jump["flanks"]["downstream"][key], signed=key == "q")
        u[key] = interval(jump["flanks"]["upstream"][key], signed=key == "q")
        lo, hi = d[key]
        a, b = u[key]
        require(lo-b > max(hi-lo, b-a), "unseparated "+key)
    density, pressure, entropy = [ratio(d[k], u[k]) for k in ("rho", "p", "k")]
    implied = interval([(4*p+1)/(p+4) for p in pressure])
    require(1 < implied[0] <= implied[1] < 4, "undefined compression interval")
    velocity = interval([(d["q"][i]-u["q"][1-i])**2 for i in (0, 1)])
    impulse = interval([(d["p"][i]-u["p"][1-i])*(1/u["rho"][1-i]-1/d["rho"][i])
                        for i in (0, 1)])
    for key, values in (("density_ratio", density), ("predicted_density_ratio", implied),
                        ("velocity_jump_squared", velocity), ("predicted_velocity_jump_squared", impulse)):
        recorded = interval(jump[key])
        require(all(max(x, y) <= min(x, y)*GUARD for x, y in zip(recorded, values)),
                "inconsistent "+key)
    old_d = overlaps(jump["density_ratio"], jump["predicted_density_ratio"])
    old_v = overlaps(jump["velocity_jump_squared"], jump["predicted_velocity_jump_squared"])
    require(jump["density_ok"] is old_d and jump["velocity_ok"] is old_v
            and (jump["reason"] == "possible") == (old_d and old_v), "inconsistent original verdict")
    return density, pressure, implied, entropy


def required(r):
    # The logarithmic derivative is 20(r-1)^2 / [3 r (4r-1)(4-r)].
    require(1 < r < 4, "compression outside the finite shock domain")
    return (4*r-1)/((4-r)*r**(5/3))


def check(jump):
    """Consume front.jump output. Invalid input raises ValueError, never a physical verdict.

    Overlap is only a necessary condition. It does not enforce the velocity
    relation or restore correlations lost by taking separate flank extrema.
    """
    try:
        density, pressure, implied, entropy = inputs(jump)
    except (KeyError, TypeError, ArithmeticError) as exc:
        raise ValueError("malformed jump intervals") from exc
    result = dict(density_ratio=density, pressure_ratio=pressure, pressure_density_ratio=implied,
                  entropy_ratio=entropy, density_guard_only=False,
                  common_density_ratio=None, required_entropy_ratio=None)
    if not overlaps(density, implied):
        return dict(result, status="density_disjoint")
    lo, hi = max(density[0], implied[0]), min(density[1], implied[1])
    # Roundoff-only overlap uses the hull of the nearest endpoints, without
    # clipping either into the physical compression domain.
    common = sorted((lo, hi))
    expected = interval([required(r) for r in common])
    result.update(common_density_ratio=common, required_entropy_ratio=expected,
                  density_guard_only=lo > hi)
    return dict(result, status="overlap" if overlaps(entropy, expected) else "entropy_disjoint")
