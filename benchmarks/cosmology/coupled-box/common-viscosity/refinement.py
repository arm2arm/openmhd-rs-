#!/usr/bin/env python3
"""Compare 24 scaled layer exchanges at a single expansion factor. See REFINEMENT.md."""

import argparse
from decimal import Decimal, localcontext
from hashlib import sha256
import json
import math
from pathlib import Path

import check_common as c


HERE = Path(__file__).resolve().parent
ORIGINAL = "68aa57d4b1eb798c0847ff275a6503583e4327846ddff34e150f123e0ecb8a11"
POLICIES = ("drift", "linear")
SIDES = (16, 32, 64)
CLOCKS = (192, 384, 768, 1536)
END = 0.25 * 2.5**(1/192)
D = 0.25 / 0.4
GAS = 0.16 * c.MEAN
BASE = ("step a tau gas_mass dm_mass momentum net_force gas_force max_acc max_speed "
        "gas_energy dm_kinetic layer_energy mesh_self tree pair_identity groups covered "
        "gas_cos gas_sin dm_cos dm_sin min_rho min_p").split()
WORK = ("energy_defect expansion_work face_work gas_work mass_transport face_error "
        "kick_residual cfl").split() + list(c.PAIRED)
PROFILE = ("rho", "q", "pressure", "entropy", "dm_x", "dm_q")
# Positive abscissae and weights for the 8-point Gauss–Legendre rule on [-1,1].
GAUSS = ((0.1834346424956498, 0.3626837833783620),
         (0.5255324099163290, 0.3137066458778873),
         (0.7966664774136267, 0.2223810344533745),
         (0.9602898564975363, 0.1012285362903763))


def key(policy, n, clock):
    return f"{policy}-scaled-{n}-{clock}"


CASES = {key(p, n, clock): (p, n, clock)
         for p in POLICIES for n in SIDES for clock in CLOCKS}
SHARED = frozenset(CASES).intersection(c.CASES)


def shift(u):
    return 0. if u in (0., 0.5, 1.) else D * math.sin(math.tau*u) / math.tau


def label(x):
    """Invert the strictly increasing initial sheet x(u) at Eulerian boundaries."""
    if x in (0., 0.5, 1.):
        return x
    lo, hi = 0., 1.
    for _ in range(60):
        mid = (lo + hi) / 2
        if mid + shift(mid) < x:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def quadrature(lo, hi, q, panels):
    """Integrate momentum, unresolved kinetic energy and internal energy in u."""
    half = (hi-lo) / (2*panels)
    samples = []
    for j in range(panels):
        centre = lo + (2*j+1)*half
        for node, weight in GAUSS:
            for u in (centre-half*node, centre+half*node):
                jac = 1 + D*math.cos(math.tau*u)
                rho = GAS / jac
                v = shift(u)/2
                dm = GAS * half * weight
                samples.append((dm*v, dm*(v-q)**2/2, dm*c.K0*rho**(c.GAMMA-1)/(c.GAMMA-1)))
    return tuple(map(math.fsum, zip(*samples)))


def smooth(n):
    """Independent initial plane integrals and the energy absent from the stored state."""
    edges = [label(i/n) for i in range(n+1)]
    gas, dm, variance, convexity, errors = [], [], [], [], []
    for i, (lo, hi) in enumerate(zip(edges, edges[1:])):
        mass = GAS * (hi-lo)
        momentum = GAS * D * (math.cos(math.tau*lo)-math.cos(math.tau*hi)) / (2*math.tau**2)
        q = momentum / mass
        heat = c.bound(mass, n)
        gas.append((mass, momentum, 0., 0., heat + momentum*q/2))
        u = i/n
        dm.append((0.84*c.MEAN/n, u+shift(u), shift(u)/2))

        coarse = quadrature(lo, hi, q, 1)
        fine = quadrature(lo, hi, q, 2)
        c.check([fine[0]], [momentum], "smooth momentum quadrature")
        c.require(fine[1] > 0 and fine[2] > heat, "nonpositive subcell excess")
        errors.append((abs(coarse[0]-fine[0])/mass,
                       abs(coarse[1]-fine[1])/heat, abs(coarse[2]-fine[2])/heat))
        variance.append(fine[1])
        convexity.append(fine[2]-heat)
    sensitivity = dict(zip(("velocity", "variance_over_heat", "convexity_over_heat"),
                           map(max, zip(*errors))))
    c.require(max(sensitivity.values()) < 1e-10, "initial quadrature sensitivity")
    s, v = math.fsum(variance), math.fsum(convexity)
    return gas, dm, dict(variance=s, convexity=v, smooth_excess=s+v,
                         quadrature_max_change=sensitivity)


def seed(first, gas, dm):
    """The stored K0 energy omits both smooth excesses. Each DM label is a point."""
    start, field = first["START"], first["FIELD0"]
    c.require(len(start) == len(field) == len(gas) == len(dm), "initial plane count")
    for i, (state, expected, actual, particle) in enumerate(zip(start, gas, field, dm)):
        c.check(state, expected, f"plane {i} mass, momentum or K0 energy")
        c.check([actual[3]], [particle[0]], f"label {i} DM mass")
        c.check(actual[4:6], particle[1:], f"label {i} DM position or q", 1e-10)


def identical(directory, archive, name, pins):
    """Verify both archived hashes and compare the unmodified byte streams, including LFs."""
    for suffix, field in (("csv", "csv_sha256"), ("visc", "ledger_sha256")):
        filename = f"{name}.{suffix}"
        raw = (archive / filename).read_bytes()
        c.require(sha256(raw).hexdigest() == pins[field], f"{filename}: changed reference")
        c.require((directory / filename).read_bytes() == raw, f"{filename}: changed overlap")


def inventory(directory):
    expected = {f"{name}.{suffix}" for name in CASES for suffix in ("csv", "visc")}
    observed = {path.name for path in directory.iterdir() if path.suffix in (".csv", ".visc")}
    c.require(observed == expected, f"wrong file inventory: {sorted(observed ^ expected)}")
    raw = (HERE / "results.json").read_bytes()
    c.require(sha256(raw).hexdigest() == ORIGINAL and len(SHARED) == 8, "wrong overlap archive")
    previous = json.loads(raw)["cases"]
    for name in sorted(SHARED):
        identical(directory, HERE / "rows", name, previous[name])


def power_bracket(base, exponent):
    """Binary64 values on either side of the power, nearest first.

    Preserve the actual binary64 operands, including the rounded exponent.
    Converting decimal spellings or using the rational 5/3 changes the power.
    """
    c.require(0 < base < math.inf and math.isfinite(exponent), "invalid power operands")
    with localcontext() as ctx:
        ctx.prec = 80
        value = Decimal.from_float(base) ** Decimal.from_float(exponent)
        nearest = float(value)
        c.require(0 < nearest < math.inf, "unrepresentable power")
        rounded = Decimal.from_float(nearest)
        if rounded == value:
            return (nearest,)
        other = math.nextafter(nearest, math.inf if rounded < value else 0.)
        return nearest, other


def portable_k0():
    # The common header is fixed across all cases. Compute it independently
    # of the local libm and require this particular binary64 value.
    return (0.018 * 0.018) / (c.GAMMA * power_bracket(GAS, c.GAMMA-1)[0])


def verified_bounds(before, planes):
    """Verify only the power choice. All derived transfers are rebuilt by check_common."""
    n = len(before)
    c.require(n == len(planes), "wrong number of heat bounds")
    k0 = portable_k0()
    bounds = []
    for i, (state, row) in enumerate(zip(before, planes)):
        mass = state[0]
        heat = c.thermal(state)
        reference = c.bound(mass, n)
        # Keep the original absolute checks before resolving cancellation
        # between the thermal energy and the entropy floor.
        c.check(row[:3], (reference, heat, max(reference-heat, 0.)), f"plane {i} heat coefficients")
        candidates = [k0*p / ((c.GAMMA-1)*n) for p in power_bracket(n*mass, c.GAMMA)]
        c.require(row[0] in candidates, f"plane {i} bound outside power bracket")
        c.require(row[1] == heat and row[2] == max(row[0]-heat, 0.), f"plane {i} heat or deficit")
        bounds.append(row[0])
    return bounds


def review(directory, name, reference, *, portable=False):
    policy, n, clock = CASES[name]
    stop = clock // 192
    csv_path, record = [directory / f"{name}.{ext}" for ext in ("csv", "visc")]
    text = record.read_text()
    steps = c.parse(text, policy, "scaled", n, clock, stop=stop)
    if portable:
        c.require(float(text.partition("\n")[0].split()[-1]) == portable_k0(), "portable K0")
    data = c.rows(csv_path, stop)
    expected = BASE + WORK + [f"{k}_{i}" for i in range(n) for k in PROFILE]
    c.require(list(data[0]) == expected, f"{name}: CSV header")
    c.require(data[0]["tau"] == 0 and all(data[0][k] == 0 for k in WORK), "nonzero initial work")
    c.check([data[-1]["a"]], [END], "common endpoint")
    gas, dm, smooth_energy = reference
    seed(steps[0], gas, dm)
    report, final = c.review_steps(csv_path, record, "scaled", n, steps, data,
                                   verify_bounds=verified_bounds if portable else None)
    initial = report["initial_thermal"]
    for k in ("variance", "convexity", "smooth_excess"):
        report[f"{k}_fraction"] = smooth_energy[k] / initial
    report["heat_over_smooth_excess"] = report["dissipated"] / smooth_energy["smooth_excess"]
    report["heat_minus_smooth_fraction"] = report["fraction_thermal"] - report["smooth_excess_fraction"]
    return report, final


def difference(left, right):
    delta = c.difference(left, right)
    for k in ("variance_fraction", "convexity_fraction", "smooth_excess_fraction",
              "heat_minus_smooth_fraction", "heat_over_smooth_excess"):
        delta[k] = right[0][k]-left[0][k]
    return delta


def decreasing(values):
    c.require(len(values) == 3 and all(map(math.isfinite, values)), "invalid ladder")
    checks = [b < a for a, b in zip(values, values[1:])]
    return dict(values=values, successive_decreases=checks, passed=all(checks))


def ladders(cases, policy):
    """Mesh uses heat itself. Clock uses magnitudes of three adjacent heat differences."""
    mesh, clock = {}, {}
    for count in CLOCKS:
        values = [cases[key(policy, n, count)]["fraction_thermal"] for n in SIDES]
        mesh[str(count)] = decreasing(values)
    for n in SIDES:
        values = [cases[key(policy, n, count)]["fraction_thermal"] for count in CLOCKS]
        changes = [abs(b-a) for a, b in zip(values, values[1:])]
        clock[str(n)] = dict(fraction_thermal=values, **decreasing(changes))
    spatial = all(row["passed"] for row in mesh.values())
    temporal = all(row["passed"] for row in clock.values())
    physical = all(cases[key(policy, n, t)]["physical_pass"] for n in SIDES for t in CLOCKS)
    return dict(mesh=mesh, clock_absolute_differences=clock, mesh_pass=spatial, clock_pass=temporal,
                convergence_pass=spatial and temporal, physical_pass=physical)


def audit(directory, *, portable=False):
    inventory(directory)
    reference = {n: smooth(n) for n in SIDES}
    results = {name: review(directory, name, reference[n], portable=portable)
               for name, (_, n, _) in CASES.items()}
    cases = {name: result[0] for name, result in results.items()}
    policies = {p: ladders(cases, p) for p in POLICIES}
    clock, mesh = {}, {}
    for name, (policy, n, count) in CASES.items():
        if n > SIDES[0]:
            mesh[name] = difference(results[key(policy, n//2, count)], results[name])
        if count > CLOCKS[0]:
            clock[name] = difference(results[key(policy, n, count//2)], results[name])
    # Accounting failures indicate inconsistent input and raise before any report is printed.
    physical = all(p["physical_pass"] for p in policies.values())
    spatial = all(p["mesh_pass"] for p in policies.values())
    temporal = all(p["clock_pass"] for p in policies.values())
    return dict(schema="c2-common-viscosity-refinement-v1", a=END, softening=1/16, k0=c.K0,
                sides=SIDES, clocks=CLOCKS, archived_results_sha256=ORIGINAL,
                byte_identical=sorted(SHARED), initial={str(n): reference[n][2] for n in SIDES},
                accounting_pass=True, physical_pass=physical, mesh_pass=spatial, clock_pass=temporal,
                convergence_pass=spatial and temporal, passed=physical and spatial and temporal,
                policies=policies, cases=cases, mesh=mesh, clock=clock)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--portable", action="store_true",
                        help="independently bracket the binary64 power in each recorded heat bound")
    args = parser.parse_args()
    result = audit(args.directory, portable=args.portable)
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(not result["passed"]))
