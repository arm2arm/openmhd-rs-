# Independent review of the fixed weighted fit

27 December 2026 UTC. I inspected `6c5f361a58b237c982628085f0961a67a6e57553`
against the [registration](WEIGHTED_KERNEL.md) at
`85e615c78d6471d7f9b42389f9b704288b9504c4`, [O2a and O2b](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a)
and the frozen fit data. Source and archive inspection only. No project
execution, build or submission.

**Clear 14 controls after matching preflight. Hold `thin_map`.** The
test correctly requires the archived rank-ratio rejection. On the
registered pivot path the interval calculation loses the ability to
certify a positive last pivot. It safely denies a map but cannot return
the required completed audit.

| Module under `three_d::bounded` | May proceed on this revision |
| --- | --- |
| `qr::tests` | `identity_and_completion`, `tiny`, `condition`, `rank_ratio`, `scaled_fit`, `repivot`, `zero_scale_and_rank`, `decision_edges`, `unsupported_inputs` |
| `design::tests` | `quotient_rounding`, `scalar_map`, `vector_map`, `interior_map`, `deficient_map` |

The [serial receipts](records/serial/) show 8 owner, 7 trace, 9 QR
and 7 design passes with the respective preflighted executables. None
covers this changed binary. Use a matching immutable locked Linux release
`moving-mesh --lib` preflight and one concurrent workflow per ready exact
name, each with one CPU, one thread and 4 GiB. Retain the three printed
`maximum_entry_error` values with uncaptured test output. After a kernel
repair, review the change and repeat preflight and all 15 controls on
the same corrected binary. Preserve any earlier failures.

## Why the thin control is blocked

The first `support-thin-phi` attempt in the [archive](records/B-FIT.tar.xz)
has exact rank 10, empty L, pivots (0,2,1,7,6,5,3,9,4,8) and final
ρ enclosed between roughly 1.37 × 10⁻¹⁷ and 4.86 × 10⁻¹⁷. The lower
κ bound exceeds 7 × 10¹⁶. Both limits fail, so rank ratio takes
precedence. The outer attempt reason `condition` does not replace that
inner verdict. The issue occurs before classification.

Here is a zero-tail witness for the [binary64 intervals](../../../crates/moving-mesh/src/three_d/bounded/qr/number.rs#L100-L112).
Let aᵢ = √Wᵢ, sⱼ be the exact weighted column norms and Cⱼ the normalized
columns. In [thin](fit/support.json), gᵢ = (zᵢ − xᵢ)² / 2⁻⁵⁴ is either
zero or one, with g₀ = 0. Put u = 2⁻⁵⁵. P2 gives

```text
(s₄ C₄ + s₆ C₆)/s₈ − C₈ = u a g / s₈
```

with componentwise products. The first reflector has v = C₀ + e₀,
τ = s₀/(s₀ + 1). For i > 0 its application to the right side gives
`u aᵢ (gᵢ − B)/s₈`, where B = Σ Wᵢ gᵢ / [s₀(s₀ + 1)] lies in (0,1).
The archived scales give 2.92 < s₀ < 2.93 and 1.65 < s₈ < 1.66.
Since vᵢ = aᵢ/s₀, changing the reflector multiplier for each tail entry
by less than 2u suffices to make the reflected C₈ tail exactly the
corresponding combination of reflected C₄ and C₆.

The [reflector](../../../crates/moving-mesh/src/three_d/bounded/qr.rs#L45-L52)
uses F = τ times D, with D = vᵀC₈ = Σ Wᵢ xᵢ zᵢ / (s₀ s₈).
The literal points and scales give 0.55 < D < 0.59 and 0.40 < F < 0.45.
The last nonzero addition in D rounds each endpoint and steps one
neighbour outward. This leaves at least half an ulp on each side of
the exact sum, or 2u. The multiplication by τ adds at least another u
on each side. Thus the margin around F is at least (2τ + 1)u > 2u.
Each component uses the interval independently, so the resulting box
contains the dependent tail above. With C₄ and C₆ pivoted before C₈,
the remaining reflectors carry that witness to zero in the last suffix.
If reached, its norm lower bound is zero and
[`tail.positive()`](../../../crates/moving-mesh/src/three_d/bounded/qr.rs#L93-L107)
rejects before a `RankRatio` audit can exist.

**Repair the proof arithmetic.** Preserve binary64 scores, pivots and
signs. Propagate separate, higher-precision directed bounds for the
fixed branch from the rational inputs through normalization, reflectors,
inverse actions and norms, as in [audit.py](fit/audit.py). Include
the rounded scores when reporting the required bounds. Repeatedly
feeding a binary64 hull back into the proof can recreate the problem.
Keep the positive-divisor rule, both thresholds and the exact
[`thin_map` assertion](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs#L447-L460).

## Other checks

* [Conversion](../../../crates/moving-mesh/src/three_d/bounded/qr/number.rs#L18-L84)
  uses a rounded seed only to locate adjacent values. Exact products
  with divisor 1 or 3 decide equality, bracket and midpoint. Parity
  breaks ties and negation reverses endpoints. The signed sixths,
  both dyadic ties and exactly representable (1 + 2⁻⁵³)/3 exercise these
  branches. Unsupported range or an unproved bracket rejects.
* [QR regression](../../../crates/moving-mesh/src/three_d/bounded/qr/tests.rs#L113-L134)
  keeps both exact endpoint checks and now compares 10¹² |d·score − p|
  ≤ d for p/d. This closes the 1/7 boundary issue in `repivot`. The
  literal entry point still uses checked binary64 inputs. The new
  internal entry point retains bounds on already converted values.
* [Assembly](../../../crates/moving-mesh/src/three_d/bounded/qr/weighted.rs)
  stops on failed surplus or rank. It normalizes retained raw L rows
  once with their original identities, uses Z = I for empty L, and
  checks the constraint verdict before forming the reduced columns.
  The order √(1/W²), reciprocal, outer square root matches the frozen
  score path. The ordered products carry M and Z bounds through the
  reduced factor and K. The inverse restores reflector signs, scatters
  by original slot and divides by that slot's scale. Left multiplication
  by Z and right multiplication by √W preserve component-major owner
  columns. Neither arithmetic errors nor refused audits return a map.
* [Corner controls](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs#L327-L387)
  match [unit8.json](fit/unit8.json). Squaring the seven samples and
  grouping by mask population gives (1,27,243) for φ and (1,19,99)
  for each A channel, weighted by (1,1/√2,1/√3). The positive lower
  corner coefficients, all 20 × 7 and 30 × 21 entries, off-block zeros
  and omitted 111 agree. The archived target ending in 4 orders masks
  001,110,011,000,101,010,100 by ID. The synthetic tests use mask order.
  Their score checks alone do not certify every K interval.
* [Interior and plane](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs#L389-L445)
  agree with the scalar records. Ring six stops at 8 and 10 observations,
  then checks all 100 entries of KM against I on 12 rows using a separate
  P2 expansion. The plane rejects at rank 6 of 10 before QR. The
  three matrix comparisons retain the absolute 10⁻¹⁰ limit. KM recovery
  alone cannot identify the particular weighted inverse.

The fit tree matches `92dfb616` at `9714fb888344f67f13356e0a903f7977a5a6433f`.
The archive SHA-256 is `3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28`.
The two unit8-00 given references and the scalar ring6, plane and thin
references match [the index](records/B-FIT.json). This decision covers
only the isolated controls. Full proof export, fit comparison and
physical use remain open.
