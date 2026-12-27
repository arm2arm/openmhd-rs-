# First assembled bounded coefficient maps

27 December 2026 UTC. This is a fixed serial check of homogeneous O2a
on one dyadic support at a time. Use the reviewed [exact inputs](DESIGN_KERNEL.md)
and [QR](QR_KERNEL.md) and the existing [unit8](fit/unit8.json) and
[graph literals](fit/support.json). All four preceding serial control
sets must have passed. Keep the 225 frozen B-FIT comparisons, export
proof, ordering and motion gates separate.

## Assembly

Stop before QR on a failed exact-rank or surplus check. Carry the original
constraint and observation numerators through conversion, rounding only
once. For numerator/3, bracket the exact quotient with adjacent binary64
values and choose the nearest by exact midpoint comparison with ties to
even. Reject any unsupported arithmetic. Take the positive square root
of 1/W², then the reciprocal, then its square root. Retain the propagated
bounds in both factorizations and in K. Empty L gives Z = I. Refuse an
uncertain or failed constraint before the reduced design. Require the
separate O2b decisions for both factors. Form the homogeneous coefficient
map K = Z (√W M Z)⁺ √W in original observation order. A failure supplies
no coefficient map. Keep exact cross-products for the 10⁻¹² inverse
score test including 1/7, as requested in the [QR review](QR_KERNEL_REVIEW.md).

## Tests

Use the locked Linux release library test binary after independent
review and matching preflight, one separate REANA workflow per name,
one CPU, one thread and 4 GiB. Keep every failure. Run the nine
original QR controls again on the changed binary. Use the following
additional exact names under `three_d::bounded::design::tests`.

| Name | Check |
|---|---|
| `quotient_rounding` | Check zero, signed 1/6 and the double-rounding example (1 + 2⁻⁵³)/3. Check both half-way choices for dyadic inputs and the exact endpoints, including sign. |
| `scalar_map` | Synthetic unit8 mask 000, one scalar P3 column. Compare all 20 × 7 K entries with the product in unit8.json. |
| `vector_map` | Same mask, all three P2 blocks. Compare all 30 × 21 K entries, including the off-block zeros. |
| `interior_map` | Scalar ring6. Both earlier attempts must stop on insufficient surplus. The last must reproduce every P2 coefficient from its samples, i.e. K M = I. |
| `deficient_map` | The planar graph must reject before a reduced fit. |
| `thin_map` | Despite full exact rank the first scalar thin attempt must give the archived QR rank-ratio verdict. An unresolved interval also forbids use, but is a failed comparison. |

For a corner channel multiply each listed positive-corner coefficient
by the corresponding mask sample and weight 1/√(1 + popcount), then
divide by the listed channel denominator. The omitted mask 111 never
enters the sum. Require maximum absolute entrywise error at most 10⁻¹⁰
for each matrix comparison. Use the independent literal expressions
and report the actual maximum. No baseline lift, field evolution, stellar
source, adaptive operation or campaign-level acceptance is part of these
controls.
