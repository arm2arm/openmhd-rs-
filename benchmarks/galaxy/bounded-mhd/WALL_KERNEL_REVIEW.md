# Independent review of the prescribed conducting face

27 December 2026 UTC. I inspected `crates/mhd-core` at
`8b829bcd4dc61addcdf4e4fd5f75d1e286ccc835` against W1–W5, B10–B12,
`wall/POLICY.md`, the corrected reducer and `WALL_CORRECTION_REVIEW.md`.
The policy and reducer match the correction at `6916bf12`. The archived
`wall/signals.json` records the prerequisite preflight and six comparator
controls. I used source, literal records and manual algebra only. I ran
no build, test, solver or workflow.

**Proceed with harness development. Fix two accepted-input errors before
freezing a reusable kernel.** Neither counterexample below occurs in the
263 prescribed requests. I found no formula or interface blocker specific
to exporting those requests. There is no candidate accuracy, rollback,
bounded-MHD or galaxy qualification here.

## Findings

### High · a weak shock can return the wrong wave speed

In `src/wall/pressure.rs:225–260` the two stopping tests control absolute
incident velocity residual and traction width. Neither controls the
relative accuracy of the small denominator in `speed = a/h`.

Take ρ = p = 1, B = W = 0, xp, a = 2⁻⁴³, zero tangential velocity and
ordinary unit geometry. Put d = 2⁻⁴⁵. W5 gives
`a_wave(x) = √15 x / √(1+4x)` and `Π(x) = 1+5x`.
Since `a_wave(d) < 4d < a_wave(2d)`, the first positive lower endpoint
is d after 45 splits. Earlier brackets have lo = 0 and cannot return.
On [d,2d] the pressure width is 5d before padding and the midpoint velocity
residual is below 2d. Both are well inside the 10⁻¹² limits, even with
the outward padding. The midpoint yields a representable compression.
Up to roundoff the reported magnitude is `(8/9)(1+3d/2)`, about 31%
below the true value near √(5/3). The conservative CFL bound covers the true
speed. Testing just that bound misses the error.

Use the cancelled W5 expression at the internal point,
`s = −(1+x) √([5p+(6+h)m] / [3ρ(1+4x)])`, with h = 3x/(1+x).
Alternatively refine until a directed interval for a/h certifies the
wave itself, rejecting unattainable accuracy. Keep both root tests and
bound both the true and reported |s| for CFL. Add this case and a sequence
approaching contact to the engineering controls, checking the wave
against the gas-only relation independently of the rounded density.

### Medium · a large tangential boost can erase the lab EMF

`src/wall.rs:235–237,271–272` subtracts W and adds it back before the
lab cross product. At xp contact take ρ = p = 1, B = (0,0,1),
v = (0,1,0) and W = (0,2⁵⁵,0). The binary64 difference rounds to
−2⁵⁵ in y. Adding W gives zero, so the routine returns zero lab EMF.
The tangential lab velocity is exactly the incident one and its EMF
is (1,0,0). All values are finite and the current checks allow this.

Copy the incident lab velocity and replace only its normal-axis entry
with the corresponding W entry for that cross product. Preserve the
separate relative normal EMF. Guard the subtraction residual too if
the relative velocity cannot meet the incident-scale accuracy, returning
a typed unresolved result. Add a cancellation control. The registered
boost components have magnitudes at most ten.

## Signs and directed bounds

* `src/wall.rs:174–245` checks identity, ordered epochs, patch, γ = 5/3,
  μ₀ = 1, positive gas, finite data and exact zero incident Bn. The signed
  axis gives positive a for compression on either face orientation.
  Tangential relative velocity and Bt/ρ are preserved. This is a prescribed
  Cartesian slip face with frozen sources. Fitted Bn, a general EOS and
  a cell update are outside this interface.
* `src/wall/bounds.rs` pads nonnegative elementary operations outwards.
  One neighbour on either side of the rounded |a| covers the literal
  subtraction. Threshold comparisons enlarge the 10⁻¹² V margin upwards.
  Stopping uses lower incident scales and upper residual and width bounds.
  An uncertain vacuum sign rejects, including the nine mathematically
  positive rounded edges. A resolved gap has its own probe-bearing error.
* `predicates.rs:11–86,112–138` uses TwoSum and a fused product residual,
  with a small-product guard. This requires nearest rounding, gradual
  underflow, genuine fused `mul_add` and no reassociation. At contact the
  signs of `3ρc²−5p−3|B|²` must be nonnegative at c and strictly negative
  at its predecessor. This selects the exact binary64 ceiling. Waves
  are both zero. `tests/wall.rs:48–50` permits either of two floats for
  the mixed field. Pin the unique literal ceiling independently there.
  The separate exactly representable speed-one control is useful.
* For fans W3 is evaluated without division by field strength. With
  X = 5p+3|B|², Y = 5p+3|B|²t and C = (3|B|²a)² 3ρ, the mixed predicate
  first requires `D = 4(X³−Y³)−C > 0` before testing `D²−16Y³C`.
  The gas-only sign is that of `45p(1−t)²−3ρa²`. Reversing the sign
  for increasing t is correct. The head a−cf₀ bounds the tail in
  magnitude, and the CFL calculation uses the outward sum.
* For shocks `Π−P₀ = x[5p+(6+h)m]`, `p★−p = x(5p+mh²)` and
  `a_wave² = (Π−P₀)3x/[ρ(1+4x)]`. The cleared sign at
  `predicates.rs:140–154` agrees. Doubling keeps zero as the lower
  bound. Splits check the dyadic history. The lower h endpoint bounds
  the true |s| from above via |a|/h. The pressure map retains x and
  evaluates each endpoint separately.

For the strongest `ten` rows the archived ρ★ ≈ 3.904085 places x in
(30,31). Adjacent x values are 2⁻⁴⁸ apart. A conservative width count
for such a bracket is below the gate. In units of each result's binary64
spacing, the widths of m and P₀ are at most 4 and 6 (one nonzero B
component). For 3x, 1+x, h, 6+h, (6+h)m, 5p+(6+h)m, the jump and Π,
successive upper bounds are 3, 3, 8, 5, 15, 18, 21 and 24. These follow
by propagating endpoint differences in their binades and allowing one
spacing for rounding plus two for padding per operation. For example
the unpadded width in h is at most `(3·2⁻⁴⁶ + 9·2⁻⁴⁸)/31`, below six
spacings of 2⁻⁵¹. Thus `24·2⁻³⁸ < 10⁻¹² P₀`. This is a precision
budget. The actual endpoints, residuals and counts still need comparison.

## Exchange and next evidence

The outward stress is Πn. Mass, tracer and induction fluxes vanish.
Lab energy gains W·(Πn) once. Gas receives I = −area Δt_weight Πn,
torque (face−origin)×I and work W·I. Support receives their negatives.
A joint boost b changes work by b·I and lab EMF by b×Bt★. The relative
normal source keeps the positive sign n·(vt×Bt★). No mirror pressure
enters the physical solve.

All eleven mutation paths have corresponding errors. The largest finite
speed makes the upper target infinite and fails at `ShockBracket` before
doubling. Zero steps on the double shock reaches `ShockBisection` with
zero counts. Map Rust variants explicitly to the frozen reason and stage
strings. Preserve the immutable expected owner across patch and epoch
mutations. Bind the input digest, normal, profile, tracer fractions,
weight and actual binary in the harness. Export binary64 values as
round-tripping JSON numbers. Short decimal **strings** are taken literally
by the reducer and can destroy exact dyadic history.

Keep the 252 B10 comparisons separate, capturing the selected conservative
states and fallback before completion in `src/lib.rs:610–686`. The pure
by-value solve supplies no rollback witnesses. Retain the actual owner,
gas, tracer and both ledger snapshots for all 83 rejections. Require the
matching preflight, complete independent reduction, 150 rotation pairs,
120 boost pairs and negative archive controls in the correction review.
