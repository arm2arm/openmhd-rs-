# First bounded QR controls

27 December 2026 UTC. This slice covers the independent, serial
factorization in [O2a and O2b](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a).
The [control review](FIT_CONTROLS_REVIEW.md) permits this fixed-geometry
work. No physical field, mesh update, time step, fit export or adjoint
comparison is part of these tests.

## Inputs and policy

Use the [frozen algebra inputs](fit/controls.json) from `92dfb616`,
after exact row selection for L. Pass binary64 literals as exact dyadics.
Keep the original row identities for L and completion indices for the
reduced design. Carry an outward interval through every elementary
operation, independently of the deterministic binary64 score used for
the pivot. Include the score at each proof checkpoint. Retain the
normalizations, transient scores, pivots, signs, reflectors, triangular
matrix, completion, inverse actions, norms and condition estimates.
No reassociation, fused contraction, alternate pivot on a tie, SVD
fallback or threshold tuning. The score uses the scaled sum of squares.
The interval encloses the root of the sum of squares directly. Reject
unsupported range, zero-crossing divisors and ambiguous decisions.

Require every ratio at least 1/10,000,000,000 and Frobenius condition at
most 100,000,000. Compare to the exact rational limits, giving ambiguity
priority over rank ratio and rank ratio priority over condition. Admit
the exact limits. The L unit test receives the retained rows directly.
The separate trace tests cover exact elimination. A refused factor
cannot provide an inverse action for a fit.

## Isolated release tests

One REANA workflow per exact library test name below, under
`three_d::bounded::qr::tests`. Use the same locked Linux release
executable after independent review and its own immutable preflight,
one CPU, one thread and 4 GiB each. Preserve all failures.

| Test | Required outcome |
|---|---|
| `identity_and_completion` | L exact, retained 0 and 3. Equal norms select 0 even with reversed storage. R is identity, κ contains 2, the positive last coordinate spans the nullspace. |
| `tiny` | L tiny, nonzero 2⁻²⁰ offset. Accept and retain both directions. |
| `condition` | L kappa, 2⁻²⁶ offset. Reject on condition alone. |
| `rank_ratio` | L rho, 2⁻³⁴ offset. Both limits fail. Return rank ratio. |
| `scaled_fit` | Exact scales 2, 4, 8, original pivot order, signs −,+,−, κ contains 3 and the frozen unscaled left inverse. |
| `repivot` | Exact scales 2, 5, 7, pivots 0, 2, 1, signs +,−,+, frozen unscaled left inverse. |
| `zero_scale_and_rank` | Reject the zero column in the literal and the exactly zero trailing norm in a duplicate axis pair. |
| `decision_edges` | The two crossings, zero-containing divisor and infinity give unresolved. The exact two limits pass. Ambiguity takes priority over rank failure. |
| `unsupported_inputs` | Reject empty, ragged, underdetermined, duplicate-ID, nonfinite and unrepresentable input. |

Require an entrywise error at most 10⁻¹² for the two left inverses
and inclusion of each exact value in its reported bounds. The diagnostic
inverse uses the original column order and the full inverse scales.
The separate proof reducer, real trace and design conversion, weighted
fit, full K/C/G, reverse peers and all 225 independently bound comparisons
remain prerequisites to accepting B-FIT.
