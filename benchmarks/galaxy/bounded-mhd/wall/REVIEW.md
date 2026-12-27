# Independent B-WALL input and wave-curve review

27 December 2026 UTC · Independent AI source and literal review.

**Ready for independent scalar reference runs after immutable preflight.**
The 252 inputs and the W2/W4 calculation are suitable for collecting
`a`, the vacuum integral, signed distance and, on the 180 regular
positive rows, density and both pressures. Check the signed predictions
below even when the script reports `threshold`. That label is prescribed
by the input. It cannot certify the physical side of the threshold.

**Candidate implementation still needs a frozen comparison procedure.**
The pressure equations support a fixed, source-free, single-face solver.
Before implementing the registered slice, freeze the independent reducer
and typed rejection policy described below (boundary contract §§11–12).
Keep the threshold decision independent of the case name and preserve
sufficient precision in the strongest shock bracket. The packet supplies no candidate
reducer or production enclosures. The map prerequisites in §12 remain
separate. No numerical gate has been run or changed.

## Reviewed bytes

The subject is `c54ead6010ea78ed707d6c279a7a9ee0873a1b02`, wall tree
`940448ce128a8e14a8064969c90ef0a9e055cc4f`. I read the committed blobs
with `git show` from baseline `48d2cd14947e437cdcbb8f5066093c63f623e497`.
The contracts and comparator below are unchanged between these commits.

| Subject file | Bytes | SHA-256 |
| --- | ---: | --- |
| `REVIEW_INPUTS.md` | 5312 | `b6fe44c39ec05a103c0c9662fd141127d2c9fb1df8d2f1da23b90ed0c2bd1b5d` |
| `incidents.jsonl` | 76517 | `53a2e366ac6278fb57b97dffcd9a9e289146d9f18928a8a178452eb3c35b3a19` |
| `inputs.py` | 2495 | `692411471621cba99eb9973d2854bf2314335afc24d4cc5e2127d2da67f56351` |
| `reference.py` | 4076 | `2591db05f9a8ec959b8bf277ea26fe4a139d17acfb2c296080ae96a96c9e73ab` |

| Governing or diagnostic source | SHA-256 |
| --- | --- |
| [W1–W5](../../../../docs/galaxy/WALL_RIEMANN_SPEC.md) | `0afaf920c3eef58ae3ffe8b9d1f9d1db13455f480057e82bb76001620b1d6bdd` |
| [B1, B10–B12, §§9–12](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md) | `2d5c189ab185f9e7db753fea344eb087efee7bf45163916cdf2f431869c2c14a` |
| [Kernel review, findings 5–6 and next controls](../../../../docs/galaxy/BOUNDARY_MHD_KERNEL_REVIEW.md) | `49f46b2979a66792ae2d9db66f7683e4b044f86022b75a8bfe51e60126adb805` |
| [Revision review, findings 2–3](../../../../docs/galaxy/BOUNDARY_MHD_REVISION_REVIEW.md) | `aa82834ddb52fbc20f8efd0e77bd457a8208b04d6ec655f30361d96342d04eb6` |
| [Mirror counterexample R1–R3](../../../../docs/galaxy/BOUNDARY_MHD_DESIGN_REVIEW.md) | `94a6ad765b33ee9347a48f2f906a33d91ed72fc5818975f102da9f69c6039085` |
| [Identity and units](../../../../docs/galaxy/INTEGRATION_CONTRACT.md) | `16b1b21791ad780510c568a93fd73a655c1fd8d66720cf9073e8e28defcbf453` |
| [Interior comparator](../../../../crates/mhd-core/src/lib.rs) | `6273070f8c26cd3aede3f7c1228069bc91f221b7be572f635a048e019fc82139` |

## Literal coverage

I inspected the keys and punctuation, case names, each normal and wall
vector, field and tangential velocity groups, and the normal velocity
column of every row as text. There are 252 distinct names and one six-key
layout. Each block below contains `xm,xp,ym,yp,zm,zp` in order, each with
suffixes `0,1,2` for lab boosts zero, (2,−1,½), (10,7,−3). Each corresponding
normal, boost and pair of lab tangential components occurs 14 times.
I found no missing combination or conflicting literal. I did not
regenerate the file or compare it numerically to a second serializer.

| JSONL lines (one-based) | Each group has 18 rows | Nominal incident speed | Expected disposition |
| --- | --- | --- | --- |
| 1–18 | rest | 0 | contact, unchanged, 18 |
| 19–36 | recede | −1 | fan, 18 |
| 37–54 | double | √(1091/800) | shock, 18 |
| 55–72 | gas | −√(5/3) | fan, 18 |
| 73–108 | gas-edge, gas-gap | −Ivac, −Ivac−cf0/10 | threshold, vacuum, 18 each |
| 109–144 | mixed-edge, mixed-gap | −Ivac, −Ivac−cf0/10 | threshold, vacuum, 18 each |
| 145–180 | minus-small, plus-small | −cf0/10, +cf0/10 | fan, shock, 18 each |
| 181–216 | minus, plus | −cf0, +cf0 | fan, shock, 18 each |
| 217–252 | ten, half | +10 cf0, −Ivac/2 | shock, fan, 18 each |

Totals are 18 stationary, 90 fans, 72 shocks, 36 edge controls and
36 gaps. With axis i and sign σ the columns are
`(σ e_i, e_(i+1), σ e_(i+2))` cyclically. The determinant is +1, including
on minus faces. Local tangents have velocity (0.3,−0.4) and field
(0.2,0.3) on rest/recede/double/mixed, (0,0) on gas and (√200,0) on
the last six groups. Thus Bn is zero, and nominal strong-field β is 0.01.
The six proper rotations cover the signed axes. The boosts stay in lab
coordinates and the torque origin is fixed in the box chart.

`inputs.py:8–61` uses the analytic vacuum integral for generating speeds
only. It rounds the boosted Decimal components to binary64
**after** addition. Read the ASCII hex strings exactly, including the
negative zeros in some second tangents. Use the actual lab difference
for both a and vt. Adding a boost to an already rounded rest row can
change low bits. `reference.py:51–65` uses exact binary64 conversion to
Decimal before subtraction. Use the pinned file digest and case, preserve
the original bytes, and bind the constants, geometry, epochs and any
mutation to the exchange digest too. The script selects a unique name
but does not authenticate the file or metadata. Keep output decimals as
strings until high-precision reduction.

## Edge signs and rejection

Let δ = a + Ivac, using the literal field. The following are **manual sign
predictions** for the 36 edge rows, to check independently against the
recorded `threshold_distance`. A plus means a mathematical positive
rarefaction very close to vacuum. A minus means a vacuum gap. Triples
follow boost order 0,1,2.

| Family | xm | xp | ym | yp | zm | zp | δ positive / negative |
| --- | --- | --- | --- | --- | --- | --- | ---: |
| gas-edge | −−+ | −+− | −−+ | −−− | −−− | −−− | 3 / 15 |
| mixed-edge | −+− | −++ | −−− | −+− | −+− | −−+ | 6 / 12 |

For a reproducible check, take U = 2⁻⁵¹ and X equal to the magnitude in
the unboosted row, respectively `0x1.efbdeb14f4edap+1` and
`0x1.f949655c7e36fp+1`. In **both** families the hex values for xp-1 and
zm-2 give −a = X−U/2 and X−U/4, with lab spacings U/2 and U/4.
Their nearest-rounding intervals put the nominal Ivac between
X−3U/8 and X−U/4. The gas value √15 cannot tie a dyadic midpoint
(square the endpoints to check). For the mixed field, 0.2 and 0.3
round by +U/40 and −U/40. Consequently b = |Bt|² changes by
−U/200 + U²/800. Since
`dIvac/db = (3/2) ∫₀¹ u / √(5/3+b u) du` lies between 0.5 and 0.6
there, the change is negative and less than 0.003 U in magnitude.
The 110-digit input arithmetic is negligible at these separations.
Thus each literal Ivac lies strictly between X−0.38 U and X−0.25 U.
Compare each stored −a to that interval. For example gas-edge-xm-2
has X−2U, while mixed-edge-xm-2 has X+U. The signs differ.

`reference.py:66–73,104–109` returns the **input** edge class after
checking |δ| ≤ 10⁻¹⁴ cf0. Comparing that string to itself supplies no
independent physical classification. Retain the signed distance and
check the table separately. The 10⁻¹⁴ check identifies these fixtures
only. It is not a new gas cutoff. All 36 must reject positive production
under the registered uncertainty policy, including the nine with δ > 0.
Freeze an input-based interval decision at the W solve tolerance. Return
`WallVacuumThresholdUnresolved` when the sign is uncertified there,
`WallVacuumEncounter` for certified vacuum. Never branch in production
on a label. For δ > 0 the mathematical root satisfies
`0 < t ≤ δ/(3√g)`. Do not assign it zero pressure. For δ ≤ 0 record
mathematical Π = 0 separately from the absence of an accepted state.
The script omits traction on rejection. Its generic test uses δ < 0,
so any future literal equality would need explicit handling before
the fan bisection. No exact equality is represented here.

## Independent wave calculation

These are source bounds in the stated code units for the reviewed
literals only. Assume unit incident density and thermal pressure,
γ = 5/3, μ₀ = 1, frozen composition and no sources. The outward
`a = (v−W)·n` is positive for compression. In the wall frame
`vt = v−W−a n`. A perpendicular fast wave preserves vt and Bt/ρ.
Write r = ρ★, m = b/2, P₀ = 1+m, g = 5/3 and cf0 = √(g+b).
The variable `p0` in the reference means **total** P₀.

**Fan.** With p = r^(5/3) and q = u³, W1 gives
`cf(q) = u √(g+b u)`. Hence W2 is `a + 3 ∫ₜ¹ √(g+b u) du = 0`,
with r = t³, p★ = t⁵ and Π = p★ + m t⁶. The residual is strictly
decreasing, with endpoint values δ and a. The gas row has nominal
t = 2/3, r = 8/27 and p★ = 32/243. For recede, Ivac ≥ 3√g > 1,
so the physical pressure is positive. For the strong negative speeds,
`Ivac ≥ 2 cf0` follows from `g+b u ≥ (g+b)u`. Both gap families
are away from the boundary by nominally cf0/10.

`reference.py:14–36` evaluates W2 directly. A panel of half-width d
and centre c has A = g+b c and z = bd/A. The panel integral is
`6d√A Σ binom(1/2,k) z^k/(k+1)` over even k. The coefficient ratio
to k+2 is `(2k−1)(2k+1)/[4(k+1)(k+2)]`. The first correction is
negative and subsequent corrections stay negative. The upper endpoint
min(1,2t+g/b) at most doubles the affine argument, giving |z| ≤ 1/3.
Gas uses one panel with z = 0. Even the strong case needs at most
seven panels since (g+b)/g < 128. Each integrated term shrinks by
at least a factor nine, so the 200-update cap suffices. The exact
tail after the last included correction is below 10⁻⁹⁷/8 per unit
panel scale. The scales sum to at most 3 cf0 < 45. Even allowing
|z| < 0.334 for rounding, the total truncation error is below 6×10⁻⁹⁷.

**Shock.** In W4, `e = 3p/(2r) + m r`. With h = r−1,
momentum gives `T = h Π = h P₀ + r a²`. Multiplying the energy
residual by h r gives exactly `reference.py:83–92`. Expanding it
independently yields

```text
2 J(h) = (3−h)(1+h) a² − h² [5 + (6+h)m].
```

J(0) = 3a²/2 > 0, J(3) < 0 and J″ = −a²−5−6m−3mh < 0.
There is a unique crossing even though J initially increases.
The multiplier removes the pole without adding a root. Recover
`p★ = P₀ + r a²/h − m r²`. As a cross-check, W5 gives
`p★ = (3+4h+m h³)/(3−h)`. The gas term divided by r^(5/3)
starts at one and has nonnegative log derivative
`20h²/[3(1+h)(3+4h)(3−h)]`. The magnetic term further increases
p★/r^(5/3). This confirms the entropy sign. Nominal double has r = 2,
p★ = 1413/400 and Π = 1517/400. Nominal rest has Π = 213/200.
Use literal pressures for enclosure tests. The reference imports
neither the candidate W3/W5 evaluator nor an interior Riemann solve.

**Uncertainty.** Here are conservative estimates under ordinary
round-to-nearest Decimal arithmetic with finite inputs. The 115-digit
pass has unit roundoff 5×10⁻¹¹⁵. In a panel, g > 1, b < 201 and
nonzero b > 0.12. Endpoint errors grow by at most two per split over
seven panels. Allowing 10⁻¹⁰⁹ absolute endpoint error, multiplication
by b and division by A > 1 still leave ample room for 10⁻¹⁰⁵ absolute
error in z and the panel prefactor. The recurrence contracts by less
than 0.112. Even charging 10⁻¹⁰⁵ absolute error per update over
7 × 200 updates with scale sum < 45 gives less than 10⁻¹⁰⁰ additional
error. The short polynomial jump evaluation uses |a| < 143 and
r ≤ 4 with products below 10⁶, also well inside 10⁻¹⁰⁰ absolute
roundoff. These are analytical margins, without a runtime interval
certificate.

After 320 halvings, exact widths are 2⁻³²⁰ in t or 3·2⁻³²⁰ in r,
both below 1.5×10⁻⁹⁶. A wrong rounded sign can only occur close to
the root. The fan slope magnitude is ≥ 3√g. By concavity and the
chord from zero to the shock root h★,
`|J(h)| ≥ J(0)|h−h★|/h★ > 0.5 |h−h★|` away from it, since
all shock a > 1. Either bisection keeps the root or intersects the
corresponding sign-uncertainty interval. Midpoint rounding is much
smaller than the final width. Fan |dΠ/dt| ≤ 5+6m < 611. All shock
roots satisfy h > 1/16 by substitution in J, so
`|dp★/dr| ≤ a²/h² + 2mr < 5.3×10⁶` near these roots.
Even 2×10⁻⁹⁶ root error gives less than 2×10⁻⁸⁹ pressure error.
This supports the 10⁻⁸⁵ absolute two-precision check and leaves a
large margin to 10⁻¹³ P₀ and 10⁻¹³ cf0. Agreement of 115 and 145
digits alone would miss shared truncation or sign errors. Require
both passes and inspect signed distances, positivity and results on
REANA before using any output as evidence.

## Candidate checks still to freeze and verify

1. **Root coverage.** Keep W3 bisection on [0,1] and W5 on
   x = h/(3−h), starting at [0,1] with at most 128 upper doublings
   and 256 bisections. Preserve directed bounds, endpoints, counts,
   absolute and scaled residuals and oracle containment. Require both
   velocity residual ≤ 10⁻¹² V and enclosing Π width ≤ 10⁻¹² P₀,
   where V = max(cf0,|a|). Reject uncertain signs, exhaustion,
   underflow of a positive state, nonrepresentable compression and
   overflow. Never substitute a small computed residual for enclosure.

   **Precision hazard on all 18 ten rows.** Here 99 < m < 101 and
   a² > 20000, so J(2.901) > 0. Near the root h > 2.9,
   W5 gives `dΠ/dh > m h³/(3−h)² > 2.4×10⁵`. Distinct binary64
   h endpoints are at least 2⁻⁵¹ apart, already mapping to a width
   above 1.06×10⁻¹⁰, while the limit is below 1.02×10⁻¹⁰.
   Keep the x bracket through the pressure map with compensated or
   higher-precision outward bounds, including the final returned
   rounding. Collapsing the endpoints to one rounded h cannot certify
   an enclosure. This is a risk for a future implementation, separate
   from the high-precision reference.

2. **Independent state and jumps.** Reconstruct Bt★ = r Bt₀, vt,
   `cf★² = γp★/r + b r`, fan head a−cf0 and tail −cf★, or shock
   s = −a/h and mass flux j = a−s = −r s. Check the CFL bound
   and recover the reference t from the cube root of the returned
   fan density at high precision.
   For shocks compare the two sides of `F(U)−s U` in the wall frame
   using total energy E including tangential kinetic and magnetic
   energy. The invariants are j, `j v + Π n`, `(vn−s)E + vn Π`
   and `(vn−s)Bt`, with v and vn relative to the wall. Check W4
   separately. For fans use the isentrope and W2, without imposing
   a discontinuity jump across the whole fan.
   Require positive ρ★, p★ and Π on regular rows, entropy within the
   declared root uncertainty and state/jump errors ≤ 10⁻¹⁰ in incident
   units. The scalar output alone does not test any candidate.

3. **Flux and ledgers.** Use B11 once. Mass, metal, cold and ALE
   induction fluxes are exactly zero, even with fractions 1/64 and 1/4.
   Outward momentum is Π n and lab energy is Π W·n. For A use
   `(W+vt) × Bt★`. Its wall-relative normal component is nominally
   0.17 r on mild rows and 0.4√200 r on strong rows. The electric field
   has the opposite sign. With unit area, time 0, Δt = 1/32 and
   quadrature weight one on the selected face of the unit cube,
   gas impulse I = −Π n/32, torque = `(n/2−d) × I` for
   d = (1/8,−1/4,1/16), and work = W·I. Support receives the
   opposites. A joint boost u adds u·I to work and u × Bt★ to the
   lab EMF. Compare rotations in the wall frame and recompute torque
   about the declared origin, which does not rotate with the tangents.
   Transform the origin with the box under a boost. Retain the
   literal boost differences. The lab flux already includes the ALE
   transform. There is no second subtraction of Wn U.

4. **Reduction scales and diagnostics.** Freeze componentwise absolute
   errors and their maxima across rows. The stated density, field,
   pressure and speed scales are ρ₀, √P₀, P₀ and V. Corresponding
   scales for mass flux, stress, energy flux and EMF are ρ₀ V, P₀,
   P₀ V and V√P₀. Multiply stress and energy flux by area/32 for
   impulse and work, and impulse by unit length for torque. Use P₀/ρ₀
   for specific energy and P₀ for p★/r^(5/3). Keep the 10⁻¹² symmetry,
   boost and constructed ALE limits even when the expected component
   vanishes. For paired comparisons pin the same unboosted incident
   scales on both sides. No denominator depends on tiny star values
   or the lab speed of the box.
   In B10 the receding mirror gives nominal HLL traction
   `1 + P₀ − (1+cf0) = 213/200 − √(539/300) < 0`. Record explicit
   HLL, HLLD including its expected fallback on recede, and separate
   completion pressures (nominal signal-weighted thermal pressure 4/3).
   `FaceFlux` does not expose a thermal pressure. Capture or reconstruct
   the full diagnostic completion state. Never infer it from traction.

5. **Negative controls.** Use the real CellId
   `0000000000000001000000000000002a`, epochs (5,8,13), patch and
   face key as the immutable expectation. No exterior ID exists.
   The ten separate `rest-xp-0` changes are geometry 4, state 7,
   time 12, patch xm,
   γ = 1.4, μ₀ = 2, ρ = 0, p = −1, Bn = 1/8 and a = binary64 MAX.
   Reject stale metadata against the unchanged expectation and Bn
   before any projection. Exercise the pressure path for the maximum
   speed and require `WallPressureUnresolved` for overflow, a failed
   bracket or unrepresentable compression. A generic failed primitive
   conversion would leave this branch untested.
   `double-xp-0` with zero bisections must fail with
   `WallPressureUnresolved`. The 72 edge/gap rows are already in
   the file. Pin a typed reason per mutation and compare unchanged
   state and ledgers, including on bracket/threshold failure. The
   eleven extra controls are specified in prose, outside the 252
   oracle invocations. Do not feed them to a unit-state scalar oracle.

Use one independent REANA workflow per case per phase after matching
immutable preflight, with ready cases concurrent, one CPU, one native
and one Rayon thread, 2 GiB and five minutes each. Preserve failures
and stop dependent work. I ran no scripts, tests, builds, numerical
oracles, evolutions or REANA jobs. This review relies on the scoped
periodic fixed/rigid 2.5D M1 decision. It grants no B-WALL pass,
bounded operator, reflection, moving-mesh, wind-disc or M2d approval.
