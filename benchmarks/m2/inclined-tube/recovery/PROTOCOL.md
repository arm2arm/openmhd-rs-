# Where does curl recovery change the axial field?

Registered on 30 December 2026 UTC at `29169752d` for
[#9](https://github.com/arm2arm/openmhd-rs-/issues/9). The previous
[Transverse experiment](../magnetic-traces/axis/README.md) measured
a large axial contribution during curl recovery. Resolve that term
on frozen targets. Also test a jump rule using only the computed B
vectors. No change to production methods or acceptance gates.

## Calculation

Repeat the [magnetic trace experiment](../magnetic-traces/PROTOCOL.md)
at N = 16 only through t = 1/16. Use a stationary periodic 16 × 16 × 32
cubic mesh in 1 × 1 × 2 code units, binary64, γ = 5/3, μ₀ = 1, unit
density and pressure, bulk (1,1,2), field scale 0.001 and no guide
field. Keep the same seed, Heun step 1/1024, Drift material inputs
and gas evolution, topological shared-face curl, linear upwind potential
donor and two-pass rectangular correction. Retain all previous checks,
including pressure, HLLD weight, no speed shift, induction exchange,
reference hashes and geometry, positive states, conservation, residuals,
translation and three independent divergence estimators.

Repeat Jump, Transverse and Projected and require exact agreement with
the archived [Jump](../magnetic-traces/short-16.json) and
[directional](../magnetic-traces/axis/report.json) compressed pairs,
stage and flux files. Keep the original Drift baseline in every pair.
Compare two new cases, Local and Global. Neither uses the prescribed
axis for its update. The axis still defines the common initial condition
and the measured observable.

At every replay stage form C = Σ B Bᵀ from its own current curl,
including at the predictor. Local uses the two incident cells and
the six face neighbours of each, with repeated entries kept. Global
uses each box cell once and tests reliance on a single coherent plane.
For a unit face normal n set M = (nᵀ C n) C − (C n)(C n)ᵀ. This is
the sum of outer products of n × (Bᵢ × Bⱼ) over unordered sample
pairs. Project the Compact minus line half-jump with M/trace(M).
Subtract that result on the left and add it on the right, retaining
the line mean. Use zero change when trace(M) ≤ 64 machine epsilons
times trace(C)². Keep this rule fixed regardless of the results.

## Freeze each accepted target

For every accepted corrector separately retain the finite-volume
induction target T, the raw potential curl R and the actual final
curl F. Do not feed any diagnostic back into either trajectory.
Within that step use exactly the same T and R for all comparisons.
Re-solve the two screened increments once on T − R instead of two
separate Heun rates. Compare with F. Check this by a second, independent
Fourier calculation using the curl responses to three point impulses
on the actual grid. No continuum divergence operator substitutes for
the computed curl.

For each discrete derivative symbol g remove modes where |g|² is
at most 10⁻²⁴ of its maximum, giving N. For all other modes the
orthogonal projection onto the curl range is
P = T − conjugate(g) (g·T)/|g|². Use zero at null modes. Predict
the two screened results as P + rᵏ(R − P), k = 1 and 2, with
r = d/(V|g|² + d), volume V and screen d equal to the scaled
volume-weighted squared impulse response. Require agreement with both
re-solved states, the actual F and representability of R to 10⁻¹⁰
of field scale per cell. Require the re-solve residual ≤ 10⁻⁹.

For energy and mean absolute axial component sum accepted changes in
order from prior field to T, N, P, first increment and F. Normalize
to initial energy and RMS field. Verify recovery and total closure to
10⁻¹⁰. Separately report F − P to expose cancellation between the
two increments. These are signed changes of scalar diagnostics. The
intermediate fields do not define additional evolutions.

## Checks and reporting

Use one verified release test binary across these five independent
REANA workflows. First test the field rule against explicit sample
pairs, rotations or permutations and degenerate fields. Check the
spectral decomposition on transverse, longitudinal and null modes,
the first induction target, original material identity, deliberate
exchange corruption and rejected weight changes. Use a separate
workflow per control at one CPU and 3 GiB. Submit the five replays
concurrently after Rust controls pass at four CPUs and Rayon threads,
6 GiB each. Run reader controls and the reduction on one CPU and
3 GiB each. One test harness and ancillary library thread throughout.

Report all cases, both absolute gaps to the printed estimates, stroke
membership and whether Local or Global improves both against Drift.
Also compare translation error and the earlier controls. A smaller
printed discrepancy alone does not establish accuracy. Keep failed
controls and comparisons. This short diagnostic does not establish
a general method, resolution convergence or full Figure 15 agreement.
