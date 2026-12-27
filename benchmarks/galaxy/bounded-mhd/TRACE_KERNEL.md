# Exact wall constraints before the bounded QR

Registered 27 December 2026 for the serial, fixed-box implementation
per [the control review](FIT_CONTROLS_REVIEW.md). This stage takes the
target's incident planes and scaled binary64 offsets, independently of
any candidate fit. Use [O2a](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a)
and the [frozen literal rows](fit/constraints.json). No data assimilation,
QR, rank threshold, physical state change or candidate comparison occurs.

## Construction

Require sorted, distinct axes with the correct nonzero sign for each
physical plane. For A use the two tangential P2 value traces then the
normal derivative of the normal component. For the scalar use the P2
value trace, with P3 at three incident planes. Retain the component-major
coefficient order and first occurrence of restricted exponents.
Keep exact factorials. Encode all raw rows as a common positive integer
times L using the existing bounded dyadic arithmetic. The factor is
one except for P3, where multiplying by three clears the odd denominator
of 1/6. Rows are polynomials in the two free variables.

Scan rows in declared order, eliminating previously retained pivots and
choosing the first nonzero remaining column. Carry the identity columns
with the same operations. A zero residual row proves a dependency
against the earlier retained rows. Recheck these relations exactly.
Reduce common factors across both coefficients and the identity witness.
Reject malformed charts, arithmetic exhaustion or a failed certificate.
Do not classify tiny nonzero pivots as zero or export a partial system.

## Isolated controls

Use the locked Linux release library test binary with the same REANA
image, one CPU, one thread and 4 GiB per test after independent review
and immutable preflight. Run one separate workflow for each of the
following tests under `three_d::bounded::trace::tests`.

| Control | Required evidence |
|---|---|
| `direct_dependencies` | Exact and duplicate rows, the zero row and the signed combination in the five-row L control yield the registered retained rows and coefficients. |
| `tiny_pivot` | Keep the 2⁻²⁰ pivot and recover the exact factor two in the third row. Also keep a subnormal pivot before conditioning. |
| `vector_wall` | Reproduce all 15 independent x-low wall rows, with tangential traces before the three derivative constraints. |
| `scalar_edge` | At x-low and y-low retain rows 0 through 8, certify the last three dependencies and leave dimension one. |
| `scalar_corner` | At three low planes retain rows 0–15, 20–22. Require exactly −1/48 on the cubic x term at −1/2. |
| `vector_corner` | With unequal signed offsets leave dimension three from 45 raw rows. Recover the exact null traces of the three complementary bilinear monomials. |
| `interior_and_bad_inputs` | Both interior fields have zero constraints. Reject invalid axes, signs, nonfinite or unordered offsets and opposite planes. |

The tests use exact comparisons. Passing them supplies no permission
to skip the QR proofs, all original reference cases or the wall, motion,
gravity and source checks. The P1 and P2 zero-space diagnostic controls
remain separate from the physical P2/P3 selection here.
