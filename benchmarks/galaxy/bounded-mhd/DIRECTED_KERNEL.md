# Separating proof bounds from binary64 pivot scores

27 December 2026 UTC. This repair addresses the [thin-column witness](WEIGHTED_KERNEL_REVIEW.md)
on the first [weighted controls](WEIGHTED_KERNEL.md). Retain the same
rational inputs, binary64 scores, operation order, pivot choices, signs,
map comparisons and exact limits. No singular-value fallback or change to
the rank-ratio test. The scope remains fixed serial fixture geometry.

## Arithmetic

Use a separate interval for the exact expression on the selected branch.
Represent its endpoints by signed multiples of 2⁻²⁸⁸ with 512 magnitude
bits. Use the existing exact dyadic operations for comparisons, sums and
products before rounding each endpoint outwards. For the square root
and positive reciprocal find the largest grid point whose square or
product with the divisor is no greater than the target. Check the
neighbouring point explicitly and round the upper endpoint up unless
the lower is exact. Reject overflow, an unsupported range, a divisor
whose lower bound is not positive, or an undecidable comparison.

Keep the selected score and the reported binary64 bounds separate
from the proof expression. The diagnostic bounds contain both the
rounded score and the high-precision interval. Never use that hull as
the input to the next proof operation. Retain the lower and upper
integer endpoints for later independent proof inspection. Admission
still requires positive divisors and the full reported ρ and κ bounds.

## Independent tests

After review and fresh immutable preflight, repeat **all 15** original
weighted controls, including `thin_map`, on a single locked Linux release
library executable. Use the same image, 4 GiB, one CPU and single-thread
settings, one workflow per exact name. Include four more separate tests
under `three_d::bounded::qr::tests`.

| Name | Required observation |
|---|---|
| `grid_rounding` | Exact signed grid values round to themselves. Both signs of half a grid unit and a value straddling a word boundary give the two correct adjacent endpoints. Reject 2²²⁴. |
| `directed_roots` | Prove adjacency for √2 and 1/3 by exact differences. The square root of 4 and reciprocal of 8 must be exact. |
| `separate_hulls` | Adding 2⁻⁶⁰ to 1 then removing 1 gives a zero binary64 score and exactly 2⁻⁶⁰ in the proof. Report both and refuse division by that score. |
| `signed_interval_products` | Check products spanning zero, negation, division by a positive interval and rejection of a divisor containing zero. |

The thin rank-ratio test must produce a completed audit, a strictly
positive last pivot enclosure, the frozen permutation and an upper
last ratio below 10⁻¹⁰. Retain the original interior and corner limits.
Verification of exported proofs with the frozen independent reducer and
the full B-FIT campaign are separate requirements.
