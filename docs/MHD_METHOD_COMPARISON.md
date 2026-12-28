# Moving-mesh MHD in 2011, 2026 and OpenMHD-RS

[Issue #73](https://github.com/arm2arm/openmhd-rs-/issues/73) · Review of
[the Rust source at `1106c518`](https://github.com/arm2arm/openmhd-rs-/tree/1106c518534c5fc6e62f64f1326b2adba6e3368c)
on 13 December 2026. Numerical results below identify their own builds.

**Which method runs here?** Follow the state through a step or a restart.
The 3D solver carries the vector potential **A** and an auxiliary scalar
**φ** at cell centroids, then derives **B**. It follows the 2026 choice
of magnetic variables. The moving-face gas solver has much in common with
both papers. OpenMHD-RS adds its own shared-face curl, correction solve
and timestep algorithms. These choices matter when interpreting the
[measured results](#what-the-tests-establish).

| Question | Pakmor, Bauer & Springel (2011) | Springel, Mayer & Pakmor (2026) | Rust 3D path |
|---|---|---|---|
| What stores magnetic history? | Cell integrals of B and a GLM scalar | Centroid A and φ plus a separately represented periodic mean | `CellState3`, five fluid integrals and four point values. `Model3` holds the mean |
| What does ψ mean? | Independent divergence-cleaning variable | Gauge choice u·A | No independent GLM ψ in `PeriodicMhd3` |
| Which divergence drives cleaning? | ∇·B | ∇·A | Trace of an A fit. Three independent B diagnostics |
| What does a face supply? | Conservative flux including induction and GLM | Conservative gas flux and magnetic data for A | One gas exchange, induction target and numerical electromotive term |
| What changes during cell splitting? | Direct magnetic state would need a transfer rule | Interpolate A at the new centre | Conservative overlaps, fitted A and φ, rebuild B after synchronized edits |

Primary sources are the versioned full texts of
[Pakmor, Bauer & Springel, arXiv:1108.1792v1](https://arxiv.org/pdf/1108.1792v1)
and [Springel, Mayer & Pakmor, arXiv:2609.35989v1](https://arxiv.org/html/2609.35989v1).
The 2011 PDF SHA-256 is
`61291afa0e5ebeafa0b7aca2286bbe81d4395875674801c92ff7474740e87eef`.
The [M0 equation map](PAPER_IMPLEMENTATION_SPEC.md) pins the 2026 PDF.
Page references use the respective PDFs. The calculations below are
independent derivations and code review.

## Follow one moving face

Use magnetic units with permeability one. Take the normal **n** from
cell i to j, face area S, face velocity **w**ₑ and fluid velocity **v**.
The ideal-gas total energy density is
`E = p/(γ−1) + ρ|v|²/2 + |B|²/2`. Total pressure is
`pₜ = p + |B|²/2`. For a conserved density U the lab flux per area
through the moving surface is `F(U)n − (wₑ·n)U`. Solving in the
interface frame first avoids subtracting two large approximate mass
fluxes when the surface nearly follows the gas. See
[2011, Eqs. 1–5 and 13–17](https://arxiv.org/pdf/1108.1792v1#page=4)
and [2026, §5.1](https://arxiv.org/pdf/2609.35989v1#page=15).

For rest-frame fluxes `(m, p′, E′)` the transformed gas flux is

```text
f_mass = m
f_mom  = p′ + wₑ m
f_E    = E′ + wₑ·p′ + |wₑ|² m/2
ΔQ_i   = −S Δt f             ΔQ_j = +S Δt f
```

The two cells must use the same time integral including any swept-volume
correction. Pair cancellation protects global gas budgets. It cannot
establish accuracy of the magnetic update.

In 2011 the authors predict primitive states halfway in time, use a
van Leer limiter and describe an HLLD → HLL → Rusanov fallback sequence.
In Rust [the face solver](../crates/mhd-core/src/lib.rs) rotates into a
normal/tangent basis and sets a common arithmetic mean normal field.
HLLD has an HLL fallback. Rusanov is an explicit comparator. An optional
pressure-dependent HLL contribution can act on an otherwise admissible
fan. The returned `FaceFlux` also carries induction and a completed
electromotive vector. The tangential components are constrained by the
induction flux. Completing the normal component is an engineering choice
that affects A. See the [flux review](CORE_FLUX_AI_REVIEW.md).

## Two different cleaning systems

### 2011 evolves B directly

Write the interface-normal direction as x. In the static frame the
Dedner generalized Lagrange multiplier (GLM) subsystem of
[2011, §2.3, Eqs. 7–12](https://arxiv.org/pdf/1108.1792v1#page=3)
has fluxes `F(Bx)=ψ`, `F(ψ)=c_h² Bx` with split damping
`∂t ψ = −(c_h²/c_p²)ψ`. The two characteristic speeds are ±c_h.
Resolving this linear pair gives

```text
Bx* = (Bx_L + Bx_R)/2 − (ψ_R − ψ_L)/(2 c_h)
 ψ* = (ψ_L  + ψ_R )/2 − c_h (Bx_R − Bx_L)/2 .
```

This derivation explains why averaging Bx alone would omit a coupling.
For constant coefficients the divergence defect d obeys
`∂tt d + (c_h²/c_p²)∂t d − c_h² ∇²d = 0`. The paper uses a common
cleaning speed tied to the maximum fast speed, renewed at synchronization,
and an extra cell timestep bound proportional to radius divided by c_h.
A cell-dependent c_h would produce a nonuniform ψ flux even for constant B.

### 2026 evolves A in an advective gauge

Let **u** be a smoothed auxiliary velocity, **w** the centroid velocity,
`Hᵢⱼ = ∂ⱼuᵢ`, and `D_w = ∂t + w·∇`. The generator, centroid and face
generally have different velocities. Combining
[2026, Eqs. 35–42](https://arxiv.org/pdf/2609.35989v1#page=6)
with the [periodic mean, Eqs. 75–76](https://arxiv.org/pdf/2609.35989v1#page=13)
gives the ideal limit

```text
B = B₀ + ∇×A                         ψ = u·A
D_w A = (v−u)×B − HᵀA + ((w−u)·∇)A + ∇φ + u×B₀
D_w φ = α c_s² ∇·A − β c_s φ/r .
```

Expanding the spatial derivatives gives
`∂t A = v×B − ∇(u·A) + ∇φ`. This checks the transpose, sign and mean term.
For uniform translation with v = u = w and a uniform imposed B₀,
`∂t A = v×B₀` even though B stays constant. A periodic curl alone has
zero volume mean. The harmonic part is therefore essential. For constant
coefficients and zero flow the longitudinal part of A has a damped wave
speed `√α c_s`. This wave acts on a different field from the GLM wave.
Adding GLM fluxes to φ would change the equations.

[The point kernel](../crates/mhd-vector-pot/src/gauge.rs) exposes
`PointSources::rate` and `Cleaning`. The coupled
[stage](../crates/mhd-vector-pot/src/moving3/stage.rs) area-averages
the face electromotive terms relative to u, includes the negative
transpose contraction and uses centroid transport relative to u.
It splits the harmonic contribution between `(u−U)×B₀` and the stored
constant offset advanced by `U×B₀` in
[`gauge_offset_after`](../crates/mhd-vector-pot/src/moving3.rs),
where U is the reference velocity. A boost test must compare physical
fields in matched frames and account for that offset in a gauge replay.

## Where the discretizations differ

**Spatial reconstruction.** [2026, §§4.2–4.3](https://arxiv.org/pdf/2609.35989v1#page=8)
describes an area-weighted neighbour fit with a free intercept, unlimited
derivatives for the curl and limited traces for transport. A second option
uses a common quadratic polynomial. Its symmetric mixed derivatives
cancel in the trace of the curl Jacobian. Rust
[`operators3::recover`](../crates/mhd-vector-pot/src/operators3.rs)
makes this same-fit test possible. In contrast, the evolving default uses
a [shared quadratic face potential](../crates/mhd-vector-pot/src/operators3/shared_face.rs)
and a Stokes sum

```text
(C A)ᵢ = (1/Vᵢ) Σ_faces S_f nᵢf × Ā_f .
```

The two incidences of a face share Ā. Summing `Vᵢ(C A)ᵢ` over a periodic
box cancels paired contributions. This is a global mean property.
Applying an independent divergence D to the resulting cell values can
give `D C A ≠ 0`. Similarly a discrete gradient in the cleaning term
can have nonzero discrete curl.

**Measure all three.** [`independent_divergence`](../crates/mhd-vector-pot/src/operators3.rs)
returns `cell_ls`, the trace of a separate linear fit to cell B,
`face_mean`, the net outward flux of arithmetic averages divided by
volume, and `face_limited`, the same sum using the average of the two
limited linear face extrapolations. C03 uses the volume-weighted RMS
of `r div(B) / (|B| + 10⁻¹² B_scale)` with `r=(3V/4π)^(1/3)` for the
last operator. Its threshold is 0.1. A CT code's staggered-face sum
and the trace of a single fitted polynomial answer different questions.
See the [frozen operator and limits](../benchmarks/m2/c03/freeze_v1.json).

**Rate consistency.** Write C(t) for the moving curl, R for the raw
centroid A rate, and T for the conservative induction target after the
volume-rate term has been subtracted. Differentiating `B = B₀ + C(t)A`
gives a way to measure disagreement at a stage. Rust
[forms the defect](../crates/mhd-vector-pot/src/moving3/stage.rs)
and [uses a screened solve](../crates/mhd-vector-pot/src/moving3/projection.rs).
With W the diagonal volume weights, the default normal operator has the form

```text
d = T − (dC/dt) A − C R
(Cᵀ W C + diag(Cᵀ W C)) z = Cᵀ W d .
```

Here z is written in rate units. The stepper scales the right-hand side
for the increment. A small linear-system residual certifies the solve.
The remaining induction discrepancy `d − C z` needs its own measurement.
The correction and its global data dependency are project choices. See
[the archived induction comparison](../benchmarks/m2/c03/issue105/README.md).

**Smoothing and time integration.** Three places are particularly
important for anyone reproducing a benchmark.

| Operation | 2026 reference | What the 3D source does |
|---|---|---|
| Velocity for the gauge | [§4, Eq. 68 and Fig. 4](https://arxiv.org/pdf/2609.35989v1#page=11) describes a hierarchical Cartesian interpolant with shared corner data | [`SmoothVelocity3`](../crates/mhd-vector-pot/src/auxiliary3.rs) performs volume-weighted spline deposition on a uniform periodic lattice. It tries 4, 2, then 1 intervals per axis as needed, and differentiates a tricubic interpolant. There is no local daughter hierarchy here. |
| Endpoint update | [Eqs. 80–92](https://arxiv.org/pdf/2609.35989v1#page=16) use a predictor and two rates. Eq. 89 corrects the second advection velocity using the observed centroid displacement | [`PeriodicMhd3`](../crates/mhd-vector-pot/src/moving3.rs) reconstructs the predicted endpoint, uses stage-specific centroid velocities and conservative swept volumes, and averages rates for a shared Heun step. |
| Scalar at stage two | Eq. 90 keeps the initial sound speed and div(A), with updated radius and predicted φ | [`CleaningStage::endpoint_rate`](../crates/mhd-vector-pot/src/gauge.rs) implements the frozen-source control. The coupled [`rates_scheduled`](../crates/mhd-vector-pot/src/moving3/stage.rs) reevaluates sound speed and div(A) from the predicted state. The two formulas coincide only in special cases. |

For a diagnostic of the last difference let primes denote the predicted
state at the new geometry. Subtracting the printed second rate from the
coupled rate at the same φ′ and r′ gives

```text
ΔC₁ = α [(c′_s)² div′(A′) − c_s² div(A)] − β (c′_s − c_s) φ′ / r′ .
```

For identical first stages the resulting φ difference is `Δt ΔC₁/2`.
A constant-state test can therefore pass both implementations. Keep the
[isolated source tests](M0_OPERATOR_CHECKS.md) and the coupled tests
separate. Compare through a complete period with nonconstant sources,
nonzero mean field and a changing stencil before drawing broader conclusions.

**Different clocks and edits.** [2026, §§5.2–5.3](https://arxiv.org/pdf/2609.35989v1#page=16)
distinguishes shorter-neighbour gas exchanges from cell-local A updates.
Rust [`LocalSteps3`](../crates/mhd-vector-pot/src/moving3/local_steps.rs)
uses dyadic bins, predicts passive values and posts midpoint exchanges
with a per-face cursor. [Moving clocks](../benchmarks/m4/moving-bins/RESULTS.md)
and [changing contacts](../benchmarks/m4/topology-clocks/RESULTS.md)
have their own evidence. A contact can appear between existing owners
during a window. A split or merge changes the set of owners. The latter
[requires synchronization](../benchmarks/m4/adaptation/README.md).
[`remap.rs`](../crates/mhd-vector-pot/src/moving3/remap.rs) redistributes
conserved quantities by overlap, fits the new A and shifts surviving
point values with their centroid displacements. Using a parallel transfer
rule for φ is a project decision. No open flux register crosses a cell edit.

## What the tests establish

The [2011 Orszag–Tang test](https://arxiv.org/pdf/1108.1792v1#page=6)
is two-dimensional. The [2026 3D test](https://arxiv.org/pdf/2609.35989v1#page=27)
adds a velocity perturbation. OpenMHD-RS
[C03](../benchmarks/m2/c03/README.md) uses the perturbed vortex at
t = 1 and a blast at t = 0.02 in a periodic unit cube with γ = 5/3,
μ₀ = 1 and double precision. The CT128 endpoint is an independent
Athena++ reference. Passing its envelope does not establish agreement
with every published moving-mesh result.

### Gauge and field preservation

The [rigid-wave replay](../tests/reference/m2c_oblique_wave/c02-rigid-standing-gauge-audit-20261206/verification.json)
covers 768 stages in three frames with a constant gauge shift.
[Two 27-cell deforming tests](../tests/reference/m2c_oblique_wave/c02-deforming-nonconstant-gauge-20261206/verification.json)
check nonconstant φ over one step for each of the topological and
periodic-metric stencils. The
[six longer constant-shift chains](../tests/reference/m2c_oblique_wave/b01-gauge-20261214/README.md)
now reach 31/128 of a period for the standing wave and 32/128 for the
travelling wave. These experiments answer three separate
questions. The [M2 task](ROADMAP.md) for a full period of irregular
deformation with evolving gauge and mean remains open.

### Wave clocks and vortex accuracy

[Issue #104](https://github.com/arm2arm/openmhd-rs-/issues/104) asks
why lowering a localized ceiling sometimes increases the B error.
The [original comparison](../benchmarks/m4/mhd_local_steps/ISSUE_104.md)
passes 3/8 for each of two builds, with different failing families.
On `9770fd00` all five reversals persist at identical synchronization
times. The cap changes the bin populations and thus which predicted
values enter intermediate updates. Two reversals disappear with finer
global references. The other three survive. Holding the partition fixed
and halving actual intervals twice gives [8/8 passes](../benchmarks/m4/mhd_local_steps/ISSUE_104_NEWTON.md)
at t = 1/8, with a 16.13–16.36× drop in the magnetic discrepancy.
Retain the original gate as a cap-sensitivity regression. Make any
decision about adopting the independent time-convergence result explicit.

[Issue #105](https://github.com/arm2arm/openmhd-rs-/issues/105) reports
good local/global agreement while both trajectories fail against CT128.
The [fixed-chart control](SOLVER_REVIEW.md) changed only the pressure
blend to full HLLD weight and moved from 0/13 to 13/13. The gas-only
van Leer change passed 0/13. This identifies a strong source of diffusion
in that fixture. It does not isolate a universal cause. The later
[Drift configuration](../benchmarks/m2/c03/RECOVERY.md#drift-28-case-review)
also changes the face sampling velocity and compensates the flux back
to the physical face. It remains opt-in.

| Drift `bdeda42e1f`, global steps | Field limits | B vector L1 | Magnetic spectrum L1 / limit | Limited-face RMS |
|---|---:|---:|---:|---:|
| Blast 64³ fixed | 12/12 | 0.011677 | 0.008671 / 0.024694 | 0.00003903 |
| Blast 64³ rigid-rest | 12/12 | 0.010813 | 0.007403 / 0.024694 | 0.00003848 |
| Vortex 64³ fixed | 12/12 | 0.035064 | 0.001423 / 0.003334 | 0.02568 |
| Vortex 64³ rigid-rest | 12/12 | 0.047438 | 0.003059 / 0.003334 | 0.02704 |

All four endpoints compare on a common 16³ grid. The two sphere
advection ladders have lower orders 2.876 and 2.943 against 1.8.
These are the [six scoped recoveries](../tests/reference/m2_c03_recovery/bdeda42e1f/outcome.json).
The [local Drift tests](../benchmarks/m4/drift-steps/README.md) reach
16³ at t = 1/4. The decisive additional comparison for the local branch
is 64³ at t = 1 on each chart, including CT128, the shared-step endpoint,
positivity, conservation, restart and the fraction of mixed intervals.

### Reproduce this review

Run from the repository root with Python 3.9 or later and the standard library.

```sh
python3 -B scripts/review_mhd_issues.py
python3 -B scripts/test_review_mhd_issues.py -v
```

[The reviewer](../scripts/review_mhd_issues.py) decodes archived
synchronization times, separates abandoned posts, checks the matched
clocks, rechecks error norms and recomputes shell differences and
sphere order bounds. It pins the original freeze and verifies the
Drift report hashes against the outcome. It consumes reduced quantities,
including the stored field L1 errors. It cannot regenerate cell fields
or rerun the Riemann solves. Exit zero means the record is internally
consistent, including its failures.

On 13 December 2026 the [six tests](../scripts/test_review_mhd_issues.py)
passed under Slurm (Python 3.9.25) and REANA (Python 3.11.6) with
one CPU and 1 GiB per job. The numerical summaries were byte identical.
The SHA-256 of stdout from the first command, including the final newline,
is `7020fda63336fd5468ff23e94bbb9d318de9e495c6a7739f0992d1ea2caa711c`.

## A separate constraint on gravity

The cloud calculations in [2011, §5](https://arxiv.org/pdf/1108.1792v1#page=9)
and [2026, §6.14, Eq. 116](https://arxiv.org/html/2609.35989v1#S6.SS14)
share a barotropic pressure law. They differ in rotation, mass-to-flux
ratio, ambient density and boundary treatment. The later case calls for
periodic gas and isolated gravity. A periodic PM growth test cannot
stand in for it.

Two internal inconsistencies in [the 2026 PDF, p. 32](https://arxiv.org/pdf/2609.35989v1#page=32)
affect the initial conditions carried from [#15](https://github.com/arm2arm/openmhd-rs-/issues/15)
to [#492](https://github.com/arm2arm/openmhd-rs-/issues/492).
The following are dimensional checks, with G = 6.67430 × 10⁻⁸ in cgs.

| Constraint | Printed numerical value | Independent substitution |
|---|---:|---:|
| Solid sphere, α = E_rot / E_grav = 0.01, M = 1.989 × 10³³ g, R = 4 × 10¹⁶ cm | Ω = 7.42 × 10⁻¹⁸ s⁻¹ | Ω = √(3αGM/R³) = 2.495 × 10⁻¹³ s⁻¹. The printed Ω gives α = 8.85 × 10⁻¹² |
| Minimum softening L/50,000, L = 10¹⁷ cm | 2.5 × 10¹² cm | 2.0 × 10¹² cm |

Resolve both choices against a reference input deck or author clarification
before freezing a reproduction. On 28 December 2026 the
[arXiv version](https://arxiv.org/abs/2609.35989) still listed v1.
The [paper's data availability statement](https://arxiv.org/html/2609.35989v1)
directs requests to the corresponding authors. The
[rotating source experiments](../benchmarks/gravity/ISSUE_492.md) instead
use a smooth overdensity, differential rotation, an adiabatic ideal gas
and a fixed softening in code units. A run using the dimensionless constraints
could be labelled an independent interpretation. Neither choice has been
applied to the solver. Keep a separate ledger for gas work, gravity,
magnetic amplification and angular momentum. The [existing gravity
controls](../benchmarks/m4/adaptation/GRAVITY.md) cover a different regime.
