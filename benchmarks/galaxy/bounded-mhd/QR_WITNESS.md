# Serial QR witness registration

27 December 2026 UTC. This diagnostic records a completed O2a/b QR on
fixed, dimensionless inputs. It has no time evolution, EOS or field state.
The [writer](../../../crates/moving-mesh/src/three_d/bounded/qr/witness.rs)
reads a `Factor` through `Factor::witness_json(&self) -> Result<String, qr::Error>`.
For weighted rejections, `weighted::Refusal::witness_json` has the same
signature and accepts only a completed rejected constraint or reduced
audit. Both return one JSON object or an error. Empty, rank-deficient,
zero-scale and arithmetic exits without a completed audit have no record.

## Wire

The only fields are `kind` (`constraints` or `reduced`), `ids` in original
column order, winning `pivots`, `scores` in transient order as one list of
`[id,scorehex]` pairs per step, `beta_signs`, `null_signs` (empty for reduced),
`cuts`, `metrics` and `verdict`. IDs come from the first score row. Check
the swaps against all later rows and the original slots when retained.
The four verdicts are `admissible`, `rank-ratio`, `condition` and
`BoundaryQRDecisionUnresolved`.

Use exactly the [frozen proof keys](fit-comparison/README.md#qr-proof-records)
for `cuts`, including both norms, and `kappa_F` and every `rho.i` for
`metrics`. Each value is `[scorehex,low,high]`. A score is the 16 lowercase
hex digits of binary64 `to_bits()`, including the zero sign. Each endpoint
is `[sign,-288,words]` with 16 little-endian unsigned 32-bit words. Sign
zero occurs exactly for zero magnitude. Only `Value::proof()` supplies
these endpoints. The display hull is checked separately. As the
[directed review](DIRECTED_KERNEL_REVIEW.md#limits-for-later-proofs)
explains, raw grid intervals can be narrower than the independent decimal
replay. Propagation of the submitted widths, the frozen reducer comparison
and B-FIT qualification remain separate.

## REANA controls

After review and matching immutable preflight, pin the source, locked
Linux release `moving-mesh --lib` executable, name inventory and image
from the [directed controls](serial_controls.py). Submit one workflow per
exact name concurrently, each with one CPU, one thread and 4 GiB. Keep
the receipts, digests and failures. Require exactly one selected test,
one pass and zero failures per workflow. These are prospective checks.

Prefix every name with `three_d::bounded::qr::witness::tests::`.
All `witness_*` tests decode the record and compare the IDs, every score
bit, endpoint word and key against the audit. Set `OPENMHD_QR_WITNESS`
to a fresh output filename for that workflow. The test writes one ASCII
JSON object and a newline after checking it. Without a filename use
`--nocapture` for a single JSON line in the test log. Add `--ignored`
for the six weighted tests in the second table.

| Ordinary test | Required observation | Cuts / metrics |
|---|---|---:|
| `witness_identity` | L IDs 0,3 in that order. Repeat and check reversed storage separately. | 26 / 3 |
| `witness_repivot` | Reduced [repivot input](fit/controls.json), pivots 0,2,1. | 44 / 4 |
| `witness_rank_ratio` | L offset 2⁻³⁴, rank ratio takes priority. | 26 / 3 |
| `witness_condition` | L offset 2⁻²⁶, condition rejection. | 26 / 3 |
| `witness_unresolved` | L offset binary64 1e−10, ratio hull straddles the exact threshold. | 26 / 3 |
| `separate_score_and_proof` | Negative zero score with proof exactly −2⁻⁶⁰. | No file |
| `malformed_audits` | Reject invalid shapes, permutations, signs, values, bounds and verdicts. | No file |

| Ignored test | Weighted graph and factor | Cuts / metrics |
|---|---|---:|
| `witness_thin` | First scalar thin attempt, full exact rank, positive last pivot and rank-ratio rejection. | 317 / 11 |
| `witness_interior` | Scalar ring6 after two insufficient-surplus attempts, reduced. | 317 / 11 |
| `witness_scalar_constraints` | Scalar corner, retained L. | 1029 / 20 |
| `witness_scalar_reduced` | Same scalar corner, reduced. | 15 / 2 |
| `witness_vector_constraints` | Vector corner, retained L. | 2117 / 28 |
| `witness_vector_reduced` | Same vector corner, reduced. | 92 / 4 |

The corner uses the synthetic unit8 mask 000 and ascending mask IDs from
[the design tests](../../../crates/moving-mesh/src/three_d/bounded/design/tests.rs).
Preserve this observation order when replaying. The registered mesh owner
cases have a different persistent-ID order. For the interior and both
corners require admissibility. The thin case retains the original
[positive-pivot requirements](DIRECTED_KERNEL.md#independent-tests).
