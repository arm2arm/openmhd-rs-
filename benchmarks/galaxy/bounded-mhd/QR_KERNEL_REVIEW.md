# Independent review of the fixed literal QR controls

27 December 2026 UTC. I inspected `6a0096121050be9e517b44d387ffe4d9c16a6d3e`
against [the registration](QR_KERNEL.md) at
`44432e33d8282c13edf634ae3d8f68a85b60a897`,
[O2a and O2b](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a),
[the literals](fit/controls.json), [the audit](fit/audit.py) and
[the independent proof checks](fit-comparison/enclosures.py).
Source inspection only. I ran no builds, tests, preflight or workflows.

**All nine isolated controls may proceed after this build's successful
immutable Linux release preflight.** I found no false acceptance on these
literals. The score check for 1/7 has a conservative edge case below.
Use one locked library test executable, one REANA workflow per exact
name under `three_d::bounded::qr::tests`, ready cases concurrently, one
CPU, one thread and 4 GiB each. Preserve the executable and compiler
identities and an actual one-test result per workflow, including failures.
This decision covers only the registered binary64 matrices and injections.

## Checks against the formulas

- [qr.rs lines 80–233](../../../crates/moving-mesh/src/three_d/bounded/qr.rs#L80-L233)
  normalize each retained L row once or scale each reduced column once.
  At every step the code recomputes suffix norms in ascending row order
  and records scores against surviving original IDs before swapping.
  Largest score wins, with smallest ID on equality. The permutation also
  moves previous R entries and the original storage slots. The reflector
  takes β negative at zero, uses v = x − βe₁ and applies τ(vᵀy) before
  multiplying by v. R stores the positive tail on its diagonal and the
  matching β sign on the rest of that row. Right application to identity
  rows builds Q in order. The first largest absolute entry fixes each
  completion sign. Leading-column sign changes leave Z untouched.
- [number.rs](../../../crates/moving-mesh/src/three_d/bounded/qr/number.rs)
  separates ordered scaled squares for the score from direct interval
  squares. For [l,h] the absolute extrema are max(l,−h,0) and max(h,−l).
  Squares, sums and roots expand outward. Products consider all four
  corners, division requires a strictly positive lower endpoint, and
  bounds include the score. Only exact zero intervals permit the zero
  shortcuts. A cancelled score with a nonzero range cannot certify rank
  loss. Nonfinite, unsupported subnormal scores and ambiguous divisors
  fail closed. Verify round-to-nearest ties-to-even, gradual underflow
  for bounds, no contraction or reassociation and the pinned square-root
  behavior on the actual build. The source alone cannot certify these.
- [decision.rs](../../../crates/moving-mesh/src/three_d/bounded/qr/decision.rs)
  solves R against ascending unit columns, descending rows and ascending
  inner indices. Both Frobenius scans visit columns first. Exact dyadic
  cross-products compare each ratio endpoint to 1/10¹⁰. The κ limit
  10⁸ is binary64-exact. Equality passes. Any ambiguity overrides rank
  ratio, which overrides condition. Both arithmetic errors and a returned
  audit with a refused verdict must stop that attempt. Enlarging the
  observation set cannot repair a failed constraint factor.
- [The inverse action](../../../crates/moving-mesh/src/three_d/bounded/qr.rs#L235-L265)
  applies reflectors in increasing order to each coordinate RHS. The
  sign applied to coordinate i commutes with later suffix reflectors.
  Each R⁻¹ row acts on the first n coordinates, then scatters to the
  original slot and divides by **that slot's** scale, giving
  S⁻¹ P R⁻¹ Q₁ᵀ. The action requires an admissible reduced factor.
  The triangular inverse in a refused audit is diagnostic only.

## Nine source checks

For retained rows (1,0,0) and (1,δ,0), normalization gives
ρ₂ = δ/√(1+δ²) and κ_F = 2√(1+δ²)/δ. This separates the three nonzero
offset decisions without estimating a singular value.

| Exact name | Expected behavior from the frozen inputs |
| --- | --- |
| `identity_and_completion` | IDs 0 and 3 tie. ID 0 wins in either storage order. R = I₂, κ_F encloses 2 and Z is positive e₃. |
| `tiny` | δ = 2⁻²⁰ clears both gates with two retained directions. |
| `condition` | δ = 2⁻²⁶ fails only κ_F. The extra reduced case exercises the failed-verdict inverse guard independently of factor kind. |
| `rank_ratio` | δ = 2⁻³⁴ fails both gates, with rank ratio first. |
| `scaled_fit` | Scales (2,4,8), pivots (0,1,2), β signs (−,+,−), κ_F encloses 3. Inverse rows select coordinates 3, 2, 1 with multipliers 1/2, −1/4, −1/8. |
| `repivot` | Scales (2,5,7). After the first pivot, tail 1 beats 4/5. Pivots (0,2,1), β signs (+,−,+). The inverse begins with (−1/2,−3/8,0,0,0), followed by e₂ᵀ/4 and e₃ᵀ/7. |
| `zero_scale_and_rank` | The zero literal column fails before scaling. The duplicate coordinate leaves an exactly zero suffix and returns rank failure. |
| `decision_edges` | Both crossings, the zero-containing divisor and infinity reject as unresolved. The singleton uses an exact integer denominator for ρ. Both mixed failures test ambiguity precedence. |
| `unsupported_inputs` | Empty, ragged, wide and duplicate-ID inputs reject. Infinity, NaN, minimum subnormal and overflow of the direct square for maximum finite input give unresolved. |

### Inverse score precision

[tests.rs lines 117–124](../../../crates/moving-mesh/src/three_d/bounded/qr/tests.rs#L117-L124)
check inclusion of each exact rational by multiplying both endpoints by
8 or 56 in dyadic arithmetic. The score error instead uses the rounded
target. Only 1/7 is non-dyadic here. With u = 2⁻⁵⁵ and b the nearest
binary64 to 1/7, the exact target is b + (2/7)u. The limit is
36028.797018963968u. The test admits offsets through 36028u from b,
all within the exact limit, but rejects b + 36029u, still in range.
This cannot hide a failure on the frozen entries. For exact boundary
behavior compare 10¹² |d·score − p| ≤ d using dyadics for target p/d.
Keep the separate endpoint checks.

## Before wider use

The audit holds the data for **26** proof keys per completed 3×2 L
factor and **44** per completed 5×3 reduced factor. For m rows and n
columns, export n sizes, mn pre-pivot units in column order, 3n winning
tail/vv/τ entries, n(n+1)/2 upper R entries, n² inverse entries including
zeros, two norms and, for L only, m(m−n) completion entries. Retain the
ordered hexadecimal scores, identities, signs, structural zeros, scale
bounds, all ρ and κ_F separately. A zero-scale injection has only its
factor verdict. The reversed tie probe is an extra test of identity
ordering. The canonical L proof starts in retained-row order.

The nine tests do not replay all checkpoints or exercise a nontrivial
completion sign tie. Preserve endpoints exactly as decimal strings and
require the frozen reducer to propagate the full
submitted widths, including Z. Check final bounds against the original
audit, the replay and the rounded metrics from submitted R. For physical
inputs, `factor` currently starts at point binary64 values. Extend the
input path to retain exact rational L and M, the P3 divisor, and the
uncertainty of Z and the weighted design. Preserve the frozen score order
for √W by taking the square root of 1/W², then the reciprocal, then the
outer square root. Replacing these inputs by rounded points loses the
required proof. Empty constraints, physical zero spaces, real-owner
assembly and the full B-FIT comparisons remain separate.

## Source identity

The fit and comparison trees match `92dfb616` and `bc87365b` respectively.
The three reviewed Python/JSON inputs match their inventories.

| Source | SHA-256 |
| --- | --- |
| QR_KERNEL.md | `6c79b5c0d55119d57dad33ab88c37f0f23f511d9d4b653d2ed0b6e5238e7249a` |
| bounded/qr.rs | `38e85b14f1243dff0dac09af37ac72c31d22555c44d4299fb5cfe0891ac0b6b7` |
| qr/number.rs | `fe97d90c38e2364d4c1439ff7018fcebbaad861c6b6dadd4fae0a3a3fc60bb9d` |
| qr/decision.rs | `c52d672ce0327cfd42dd637f91603325ed6e70eb0e49758f8de16e1be58aa29d` |
| qr/tests.rs | `f846ca8aade8e966eef4844efff6574905f67f1e7c098fde4039fedb6f8f46cd` |
