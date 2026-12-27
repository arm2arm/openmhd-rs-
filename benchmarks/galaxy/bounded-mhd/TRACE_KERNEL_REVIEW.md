# Independent review of the exact conducting-wall constraints

27 December 2026 UTC. I inspected `f747c00a95addfd26e192fdb7d320b98c67164e8`
against [the registration](TRACE_KERNEL.md) at parent
`b0a95af87b28cf06c2764f9d5fa6930672a0f36e`,
[O2a](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a)
and the original fit packet. Source and literals only. I ran no builds,
tests, preflight or workflows.

**Five controls may proceed after matching immutable preflight. Hold
`vector_wall` and `scalar_corner` for one shared assertion fix.** I found
no defect in the row construction or elimination for these inputs.

## Exact comparison gap

[The sparse helper](../../../crates/moving-mesh/src/three_d/bounded/trace/tests.rs#L52-L58)
selects nonzero entries exactly but rounds each coefficient to binary64
before equality at lines 94–100, 115 and 140–143. For example, an exact
coefficient of 1 + 2⁻⁵⁴ would pass a check for 1. This leaves the 15
vector rows and part of the first scaled scalar row short of the
[registered exact comparisons](TRACE_KERNEL.md#L37-L47). The separate
scalar cubic check at line 144 **is exact**.

Keep the sparse indices and lengths. Compare each actual `D::components()`
to the components of `D::from_f64(expected)` directly. All expected
**stored** coefficients here are representable dyadics, including −1/16
for the scaled cubic. Alternatively require an exact component round trip
for every conversion in the helper. No kernel or tolerance change is
needed. Fixing this before preflight permits one reviewed build for all
seven after inspection of the change.

## Construction and witnesses

[trace.rs lines 123–210](../../../crates/moving-mesh/src/three_d/bounded/trace.rs#L123-L210)
use only the target field and wall chart. Strictly increasing axes exclude
duplicate and opposite patches. Lower offsets must be negative and upper
offsets positive. The [basis orders](fit/basis.json), component blocks
and first occurrence of restricted exponents match the literals. For
normal power n and derivative order m, the surviving factor is
x^(n−m)/(n−m)! for n ≥ m. The two normal signs cancel. At scalar corners
the four stored factors are 3, 3x, 3x²/2 and x³/2, so every row represents
3L. Recover L by the common divisor before recording literal coefficients.

[Elimination](../../../crates/moving-mesh/src/three_d/bounded/trace.rs#L212-L253)
applies pivot[k] × row − row[k] × pivot to both halves of [L | I].
Removing common positive content from the entire augmented row preserves
the relation U = T L. The first nonzero remaining coefficient selects the
pivot. For zero residual row i the coefficients are −Tᵢⱼ/Tᵢᵢ. The sign
flip makes the denominator positive. Lines 82–101 verify each column
exactly against earlier retained indices. Arithmetic and certificate
errors return without a partial system.

## Seven registered library tests

| Name under `three_d::bounded::trace::tests` | Independent source check |
| --- | --- |
| `direct_dependencies` | [Five-row literal](fit/controls.json) retains 0 and 3. Rows 1, 2 and 4 are 2R₀, zero and R₀ − 3R₃. |
| `tiny_pivot` | The 2⁻²⁰ and minimum subnormal 2⁻¹⁰⁷⁴ cases both require independent rows 0 and 1 and R₂ = 2R₁. |
| `vector_wall` | [x-low at −1/2](fit/constraints.json) has six y and six z value rows then three x derivative rows with entries c₁ − c₄/2, c₇, c₈. The indices and literals agree. Fix the helper above. |
| `scalar_edge` | Retains 0–8 of 12, leaving dimension one. The test reuses the verifier. Independently the literal rows give R₉ = 8R₀ − 4R₁ + R₃ − 8R₆ + 4R₇, R₁₀ = R₄ and R₁₁ = −2R₂ + R₅ + 2R₈. |
| `scalar_corner` | The three low planes retain 0–15 and 20–22 of 30, leaving shifted xyz. Exact numerator −2⁻⁴ and divisor 3 give −1/48. Fix the other sparse checks above. |
| `vector_corner` | At (−1/4, 1/2, −3/4) the three translated yz, xz, xy columns vanish on every required trace. The test checks all 45 rows and rank 27 of 30 columns. |
| `interior_and_bad_inputs` | Empty A and phi charts have 30 and 10 columns and no rows. Nine malformed charts cover range, signs, zero, nonfinite, reversed, opposite and duplicate patches. |

Use the locked Linux release library test executable after its own
successful preflight, one REANA workflow per exact name, ready cases
concurrently, one CPU, one thread and 4 GiB each. This review covers
only the serial symbolic stage before normalization and QR.

| Source | SHA-256 |
| --- | --- |
| TRACE_KERNEL.md | `1149d77b088c174247e86c9202e174c6e2b24144a048af4cf32cac86e025c69f` |
| bounded/trace.rs | `4c7ee79aca189a1f98c5a1d71062bdf2425890deb049f74d194f7b2d50033861` |
| bounded/trace/tests.rs | `2d72a0a9e363304521f0c4c0ededbe8e88f7b0b682aed7791606633f7c779e5f` |
| fit/constraints.json | `0fdff6f1d16c0605c27fadbea2f7c2d6afcec1bcae1b8e7f578b8648b09aa2b8` |

The fit tree matches `92dfb616`. The basis, constraints, direct controls
and specification match the original inventory and freeze pins.

## Addendum · 27 December 2026 UTC

**Both holds are lifted for `21e425e5b7219b8d55b81b05ea64b0ef7dab44fc`.**
The [revised helper](../../../crates/moving-mesh/src/three_d/bounded/trace/tests.rs#L52-L62)
requires every nonzero coefficient to retain its exact sign, exponent
and limbs through the binary64 round trip. This closes the rounding gap
in `vector_wall` and `scalar_corner`. The kernel, literals and seven test
names are unchanged. All seven may use the same locked Linux release
library test executable after its own successful immutable preflight,
one REANA workflow per exact name. Revised test source SHA-256
`12e281b52bbcc7d6f97c745e42d8f40870fac35c349a2fb5950b36cb8fdcace3`.
Source inspection only. No build, preflight or test was run here.
