# Independent review of the serial QR witness

27 December 2026 UTC. I inspected `8c363280308232dcce4fd691b0332130a444d860`
against parent `2114c6aa5b29bca16a07013dc15e10cc41c396f2`, the
[directed review](DIRECTED_KERNEL_REVIEW.md) and the frozen
[proof schema](fit-comparison/README.md#qr-proof-records). Source and
archived records only. I ran no project code, builds or submissions.

**All 13 registered controls may proceed after matching immutable
preflight.** I found no blocker for recording the completed audits
produced by these fixtures. Use one locked Linux release executable
for `moving-mesh --lib`, the directed image and the exact names below under
`three_d::bounded::qr::witness::tests`. Run one workflow per name
concurrently with one CPU, one thread and 4 GiB. Require one selected
pass and zero failures in each. The six weighted tests need `--ignored`.

| Test selection | Cut count / metric count per file |
| --- | --- |
| `witness_identity`, `witness_rank_ratio`, `witness_condition`, `witness_unresolved` | 26 / 3 |
| `witness_repivot` | 44 / 4 |
| `separate_score_and_proof`, `malformed_audits` | No file |
| Ignored · `witness_thin`, `witness_interior` | 317 / 11 |
| Ignored · `witness_scalar_constraints`, `witness_scalar_reduced` | 1029 / 20 and 15 / 2 |
| Ignored · `witness_vector_constraints`, `witness_vector_reduced` | 2117 / 28 and 92 / 4 |

Bind the new inventory and executable to the receipts. Use a fresh
`OPENMHD_QR_WITNESS` path for each of the 11 writers and keep the exact
file bytes and digest with the test identity. The object itself contains
no case or build ID. [Emission](../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests.rs#L133-L145)
uses exclusive creation after decoding, adds one newline and syncs.
Preserve failures and exclude partial records. The identity test emits only the
canonical order and checks reversed storage in memory.

## What is bound

The [parent receipts](records/serial/directed.json) show 19 distinct
single-test passes after preflight on `5537a039`, all with executable
SHA-256 `fc8b96155c5e0ddbd2948547d1985497d3deb351f88dba74904a05eb73d739c5`.
The largest map error was 7.32053306862212594 × 10⁻¹⁶. The thin result
reported final ρ in [1.37107187115560797 × 10⁻¹⁷, 4.85372506643100153 × 10⁻¹⁷]
and κ lower 7.97940405193833120 × 10¹⁶. The change adds a module,
registration and tests without changing QR arithmetic. The previous
receipts establish the prerequisite only.

* The [writer](../../../crates/moving-mesh/src/three_d/bounded/qr/witness.rs#L13-L149)
  borrows the actual factor, kind and slots. It validates dimensions
  before indexing, recovers original IDs from the first score row,
  checks each surviving suffix, reselects winners by score then smaller
  ID and checks swaps against the final slots. It checks signs, positive
  divisors, diagonal/tail equality, triangular zeros and reclassifies the
  metric hulls. Weighted refusals admit only completed non-admissible
  constraint or reduced audits. These have no retained slots. The thin
  test takes the real refusal from `fit`. The three literal rejections
  additionally wrap the same factor audit and require byte equality.
* The wire order is `kind, ids, pivots, scores, beta_signs, null_signs,
  cuts, metrics, verdict`. Scores use all 16 lowercase hex digits of
  `to_bits()`. Each cut and metric pairs that score with two ordered
  proof endpoints, each a sign, exponent −288 and 16 little-endian
  unsigned 32-bit words. Zero sign and zero magnitude coincide. The
  writer checks the display hull independently. The cancellation probe
  distinguishes score `8000000000000000` from exact proof −2⁻⁶⁰.
* For m rows and n columns, the cut count is
  `n(m+4) + n(n+1)/2 + n² + 2` plus `m(m−n)` for constraints.
  Sizes and units are pre-pivot and column-major. Winning tail, vv and
  τ follow step order, then upper R, constraint Z, every inverse entry
  by ascending column and descending row, and both norms. Metrics are
  κ followed by n ratios. The [reader](../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests.rs#L8-L131)
  resolves unique keys against audit entries, counts the legal inventory
  and compares the score bits and each endpoint word. It checks outer
  field order but permits dictionary keys in any order. Its counts
  depend on the audit dimensions. Check the fixed counts above again
  on collection to catch any fixture drift.
* The [literal cases](fit/controls.json) preserve sparse IDs 0 and 3,
  repivot 0,2,1 and the 2⁻³⁴ and 2⁻²⁶ decisions. For binary64 x nearest
  10⁻¹⁰, the second score is x and the exact tail x/√(1+x²) is just
  smaller. The directed binary lower endpoint reaches the predecessor
  of x, below the decimal threshold. The straddling hull therefore takes
  priority over condition failure. The [graphs](../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests/graphs.rs)
  reproduce the thin star, ring-six retries and synthetic unit8 mask
  order. The thin control retains the ten pivots, positive last
  diagonal and ratio, failed ratio and condition bounds, and rank-ratio
  precedence. The corner records use mask order, distinct from the
  archived mesh's persistent-ID order.

## Limits before comparison

Validation checks structure and internal consistency. It cannot prove
the origin of an arbitrary public `Refusal::Constraint(Box<Audit>)`.
For example, copying the lower zero R[1,0] into inverse[0,0] of a
rejected two-column audit leaves the checked shape and verdict intact.
The [mutation test](../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests.rs#L244-L283)
covers its listed corruptions. For wider use preserve the originating
factor privately or independently replay from bound inputs, including
the original IDs, completion signs and inverse.

The cut keys match the frozen inventory. A later adapter must decode
score bits to the original `float.hex()` spelling, reconstruct full R
with exact lower zeros, Z or scales and scale bounds as appropriate,
and supply decimal-string proof pairs and metric bounds. Even the exact
identity norm [1,1] is narrower than the [decimal square-root replay](fit/audit.py#L68-L80).
Enclose each derived checkpoint and propagate its full submitted width
through [the replay](fit-comparison/enclosures.py), including Z. Enclose
the original audit and rounded metrics from submitted R as well.
This decision covers only witness generation and round-trip checks.
