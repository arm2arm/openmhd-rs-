# Does the short cross quadrature explain the moving-box residual?

Registered before execution, 30 December 2026 UTC. Follow up the
[power result](../RESULTS.md). Retain the [power limits](../PROTOCOL.md)
and all previous failures. No correction, new default, long-only
substitution or escalation to a larger mesh.

## One accepted interval

Run only the first interval of the original expanding TreePM offset
guide with the **four-step** clock. Cross gas n = 3 and 6 with d = 3
and 15 dark planes. Each plane has the same 3 by 3 transverse points
or gas cells. The dark displacement uses j/d, the total dark mass
is fixed and initial dark q is zero. At each n require byte-identical
initial gas between loads and compare the d = 3 native states, all
six component bindings and both kick works to the first archived
interval within 1e−14. Changing n or d alters neither PM 30³, Gaussian
width 0.05, cutoff 0.4, spline softening 0.005 nor the clock, guide,
source order or motion. Use binary64 and the periodic unit cube.
The native signed component is

    R = Σ K Σ m q_mid · g + (a+b)/2 (U_close − U_open).

Use actual total half kicks for q_mid. Audit with the original power
account. Record the signed long and short self, pair and cross terms.
This single interval measures neither accumulated convergence nor
restart. No production code change.

## Independent cross integral on exactly these boundaries

Verify plane spreads in x, gas width, density, midpoint x velocity and
transverse speeds within 1e−10 absolute before using planar symmetry.
Require transverse periods to cover unit area. Compare projected
accelerations, never infer a general three-dimensional force result.
Let K(r) be the continuous shifted spline minus Gaussian potential in
split/tree.rs, zero at and beyond C = 0.4. The integral of K on the
transverse plane at separation z is

    P(z) = 2π ∫[u,C] r K(r) dr,  u = min(|z|, C)
    J(z) = sign(z) 2π (∫[0,u] r² K(r) dr + u ∫[u,C] r K(r) dr).

J is its odd primitive. The periodic transverse integral equals the
whole-plane integral after summing images. For gas mass m in a slab of
width w and particle-plane mass M use relative edges l,h. Sum over
the three nearest axial images. Each contributes

    U = m M (J(h) − J(l))/w
    F_g,x = m M (P(l) − P(h))/w,  F_p,x = −F_g,x.

Implement separately in Python with erf/erfc, Gauss–Legendre order
eight split at spline joins and Gaussian scales, repeating at one,
two and four panels per interval. Measure changes at each refinement.
Check 2→4 differences in binding and signed residual ≤1e−14, maximum
plane acceleration difference ≤1e−11 to treat the quadrature as stable.
Check the native integral against that reference and, where affordable,
the native doubled cross rule. Report all mismatches. Compare the signed
change in R to |R| itself. If the independent residual remains nonzero
far beyond the integration differences, do not attribute it to quadrature.

Break the independent binding change into mass, relative centroid
translation and width changes by the exact arithmetic-mean product
identity for m times the specific interaction and by averaging the
two orders of updating separation and width. Show the translation term
plus kick work and the mass and width terms separately, requiring their
sum to recover R within 1e−14. No component is injected into the gas.

## Separating sampling from trajectories

At each n evaluate both d loads at their *initial* particle positions,
with no particle work, against the same opening and closing gas of each
path. Use the native integrated long cross solve and the projected
short integral on those frozen points. Keep gas kick midpoint momenta
from the chosen path fixed. This is a passive counterfactual, not a
second integration. Compare the change with d on each fixed gas path
and with the live changes, including signs, and report the change with
gas path at each fixed d. Report the common initial gas power from q
before any kick. No fitted compensation or threshold for improvement.

## Budgets and release order

Use the previous locked offline musl release, rustc 1.101.0, LTO off,
16 codegen units, format and strict example Clippy. Run all example
methods and independent Python controls separately on REANA. Require
verified build and tests before measurements. Submit both d = 3 cases
together. Require archived reproduction and arithmetic checks before
the two d = 15 cases. Separate REANA workflow per case with one CPU,
one numerical thread, 2 GiB and timeout 900 s for Rust, 1 GiB and
timeout 900 s for Python. No additional live steps. Each boundary
retains a single integrated CIC map (≤1,000,000 candidates), hydro
image cap 100,000 and ≤500,000,000 charged short evaluations. Include
the passive native cross replay and its search in this cost, and only
add the doubled rule when four times the base node count plus its
search fits. Reserve 2,000,000 nodes per endpoint for the independent
slab audit and count them. Retain allocation failures and skip
inadmissible comparisons. Report work, RSS and elapsed time. If a
denser load fails, only its already-admissible fixed-particle diagnostics
on the sparse gas paths are available. No claim for C2 or C3.
