# Packaging serial B-FIT QR witnesses

This diagnostic covers one [O2a/b](../../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#711-numerical-qr-policy-without-changing-the-exact-map-o2a)
factor or a constraint and weighted fit on one fixed support. It consumes
completed Rust audits, including rejections with positive pivots.
It never requests a map, changes
a decision or runs a solver. The Python files use only the standard library.
The [directed arithmetic review](../DIRECTED_KERNEL_REVIEW.md) explains
why raw grid endpoints alone cannot serve as the decimal proof.

## Calling the packager

From this directory, pass the **original bytes** and independently supplied
inputs. Retain the bytes unchanged with the build identity and input source.

```python
from pathlib import Path
from qr_proof import package

audit = package(Path("identity.json").read_bytes(), "constraints",
                [0, 3], [[1, 0, 0], [0, 1, 0]])
proof = audit["proof"]
```

`package(raw, kind, ids, columns)` returns a JSON-serializable completed
[factor](../fit-comparison/README.md#qr-proof-records). Supply the ordered
original IDs and the **unscaled columns** in the same order. For
`constraints` these are the retained L rows as columns. For `reduced` they
are the weighted design columns before normalization. The dimensions
follow the serial kernel, with 1 ≤ n ≤ 30, n ≤ m and at most 30 or 768
rows respectively. The caller owns the provenance and exact selection
of these inputs. Never reconstruct them from witness cuts.

Each entry must be an `int`, a `fractions.Fraction` or
`Certified(score, lo, hi)`. Give the latter a binary64 Python float and
two finite, ordered `decimal.Decimal` endpoints from the previous proof
stage. The score may lie outside them. For an exact binary64 literal
use `Fraction.from_float`. Bare floats and booleans are invalid exact inputs.
For a weighted attempt use the original witness bytes and the exact
inputs from the same rank-qualified dyadic design.

```python
from qr_proof import package_weighted

audit = package_weighted(constraint_raw, reduced_raw, raw_l=raw_l,
                         retained=retained, observations=observations,
                         components=components, divisor=divisor)
```

* Give `raw_l` in original row order and `retained` as increasing
  zero-based indices of the independent rows. Each observation is
  `(CellId, scalar_design_row, W_squared)`. Use unsigned 128-bit integer
  IDs, exact dyadic numerator entries and positive rational squares with
  dyadic reciprocals. Supply integers or `Fraction` objects throughout.
* Both L and the scalar design use the common **numerator** convention of
  [Rust Design](../../../../crates/moving-mesh/src/three_d/bounded/design.rs).
  P2 uses ten coefficients per component and divisor 1 for scalar or
  three-component vector fields. The scalar P3 corner uses twenty and
  divisor 3. Multiply the true coefficients by that divisor exactly
  before calling. Weights have no basis divisor.
* The packager sorts complete records by CellId, then constructs the
  component-major blocks. Each column entry is
  `sqrt(1 / sqrt(1 / W_squared)) * dot(row, Z_column)`. The reciprocal
  inside the first root is exact. Follow the [frozen order](../fit-comparison/enclosures.py#L198-L220)
  even on the binary64 path. Each dot product uses the live Z scores,
  entire submitted intervals and grid state. Reconstructing Z from the
  output JSON loses the grid state.
* The result is the trial's `audit` object. With no constraints give
  empty lists for L and retained IDs and `None` for `constraint_raw`.
  This uses identity Z. A rejected constraint requires `reduced_raw=None`
  and returns no fit. A completed rejected fit keeps both the audit and
  its verdict. Other missing witnesses fail.

The caller still binds the chart, support, exact dependencies, rank
and attempt order independently. Handle zero spaces, insufficient or
deficient supports, zero scales and incomplete arithmetic exits outside
this completed-audit API. No map, retry or export guard is supplied here.

## Raw object and checked result

The UTF-8 JSON object has exactly the following keys. Duplicate decoded
keys, bare floating tokens, nonfinite constants and inexact integer types
fail. Every score is the 16 lowercase hexadecimal digits of the binary64
bit pattern, including the sign of zero.

| Key | Contents |
|---|---|
| `kind`, `ids` | `constraints` or `reduced`, and the ordered original integer IDs |
| `pivots`, `scores` | Winning IDs, and a list per step of all surviving `[id, scorehex]` pairs in transient order |
| `beta_signs`, `null_signs` | Ordered signs ±1, with empty null signs for reduced factors |
| `cuts` | Each normalization, unit entry, winning tail, vᵀv, τ, upper R, constraint Z, full inverse, `norm.R` and `norm.inv` exactly once |
| `metrics` | Exactly `kappa_F` and `rho.0` through `rho.(n-1)` |
| `verdict` | `admissible`, `rank-ratio`, `condition` or `BoundaryQRDecisionUnresolved` |

Each cut and metric is `[scorehex, low, high]`. An endpoint is
`[sign, -288, words]` with 16 little-endian unsigned 32-bit words. Its
sign is −1, 0 or 1. Exactly the zero magnitude has sign 0. The packager
converts the signed integer N exactly as (N × 5²⁸⁸) × 10⁻²⁸⁸.

The score replay fixes pivot ties by original ID and completion ties by
first coefficient index. It checks every score bit against the wire,
including the losing tails. Independently, 120-digit floor and ceiling
arithmetic propagates the proof. Square roots step outward from the
nearest result even for √1, retaining exact zero for a zero endpoint.
Every checkpoint must overlap the compiled enclosure. Submit the hull
of those **two proof intervals** as decimal strings and use its full
width in subsequent operations. Required positive divisors must stay
positive.

For signed zero, replay the native grid's singleton state independently.
Track an exact integer in units of 2⁻²⁸⁸ when possible. A nonconstant
interval stays nonconstant under addition, squaring, positive reciprocal
and square root. A product can collapse to zero through an exact zero
factor. Round the reciprocal to the grid before multiplication. An
off-grid result has positive width. This state survives widened decimal
cuts. Only a zero score with an exact native zero gets Rust's zero
shortcut on negation. Check every score bit without consulting submitted
endpoints for its sign. For a zero score the submitted grid must also
match the independently derived point or have positive width when the
replay does. This check does not authenticate every native endpoint.
Keep the original producer digests mandatory.

The returned factor carries the observed R and Z or scales, the signs,
pivots, comparison-format `float.hex()` step scores and the proof table.
Only the reported scale and metric intervals add binary64 observations.
The metric replay starts from exactly the submitted R scores, solves
inverse columns in order and scans Frobenius norms column first. The
reported bounds include the compiled outward binary64 bounds, rounded
scores and derived intervals. Both the compiled and reported decisions
must agree with the wire, applying ambiguity before ρ below 10⁻¹⁰ and
then κ above 10⁸. A mismatch raises `Rejected`. Any other exception
also fails the job. A returned rejection remains a rejection.

## Weighted and signed-zero controls

[weighted_controls.py](weighted_controls.py) registers **26 separate
REANA workflows** in `PLAN`. These are prospective checks. First verify
the [Rust receipts](../records/serial/witness.json.xz) from `7a90b8252`
with [witness_report.py](../witness_report.py) in its witness mode.
Stage that archive unchanged, the four [pinned literals](../fit/SHA256SUMS)
and the two reviewed Python files in their repository layout. Use a
clean pinned Python image without cached bytecode. The preflight reads
the seven original files by producer name, including the final LF, checks
their receipt hashes and binds the archive, literals, sources, runtime and
complete plan. It performs no factor replay.

```sh
python3 -B weighted_controls.py preflight pilot
python3 -B weighted_controls.py control "$ID" pilot/receipt.json "$PILOT_SHA256" out
```

Run the first command once after source review. Verify the receipt against
the approved inputs and pin its SHA-256 externally. Then run the second
command once per ID, concurrently when ready, with that immutable receipt
and digest. Use fresh output directories, one CPU, one thread, 4 GiB and
900 seconds per workflow, including preflight. Each control requires
byte-for-byte agreement with the preflight before replay.

| Fixture | Independent inputs and required result |
|---|---|
| Scalar and vector corners | Use the lower unit8 chart from `design.json`, the factorial powers and the raw trace rows at offsets −1/2. Remap the seven observations to the [Rust fixture's](../../../../crates/moving-mesh/src/three_d/bounded/qr/witness/tests/graphs.rs) xyz mask IDs. Both factors must admit. Reversing storage must preserve the whole audit byte for byte. |
| Wider Z | Add 2⁻³² to the upper endpoint of the largest constant coefficient by magnitude in completion column zero. Require unchanged reduced R and pivot scores, with strictly wider enclosing bounds for size zero, both norms and κ in each field. |
| Scalar interior and thin | Use the twelve ring6 final-support observations and the twelve thin first-support observations from `support.json`. Both have identity Z. The interior admits. The thin fit must retain its positive last pivot and rank-ratio rejection ahead of condition. |
| Repivot | Require −0 and positive width across zero at `R.1.2`. Changing the sign, replacing the interval with [0,0], and doing both are separate rejections. |
| Arithmetic | Negating √1 − √1 must preserve +0 despite decimal padding. Negating (1 + 2⁻⁶⁰) − 1 must give a −0 score and proof exactly −2⁻⁶⁰. |

The other negatives remove required factors or Z, change a divisor,
retained order, owner association, weight, row length or rejected verdict.
Each mutation requires a successful untouched baseline first. Only the
registered `Rejected` label counts. Require 11 passing paths and 15 named
rejections, exit zero and `weighted-proof-control-only` for every report.
Keep the receipt, input manifests, original and mutated bytes, audits,
reports, hashes, workflow status, logs and failures. The synthetic mask
ordering does not qualify the persistent-ID mesh comparisons.

## Original single-factor REANA controls

The original 42 receipts use the [archived packager](../records/serial/qr_proof_v1.py.txt)
reviewed in [FIT_PROOF_REVIEW.md](../FIT_PROOF_REVIEW.md). Their results
apply only to those bytes. The old registry and runner remain available
for fresh regression jobs after matching preflight on the new source.

Use reviewed, pinned sources and the coordinator's immutable preflight.
Keep the compiled release binary, image, workflow receipts and witness
digests together. Each Rust producer is a separate exact test under
`three_d::bounded::qr::witness::tests::`. Set `OPENMHD_QR_WITNESS` to a
fresh output file. Match each received file against its producer before
the corresponding Python jobs. Neither the packager nor the control
runner reads a reference packet or any comparison output.

| Producer | Independent columns and required outcome |
|---|---|
| `witness_identity` | First two coordinate vectors in three dimensions, IDs 0 and 3. Check identity R, positive completion, 26 cuts, outward √1 and the rounded κ score above 2. |
| `witness_repivot` | Reduced five-row columns −2e₀, −3e₀+4e₁ and 7e₂. Check pivots 0,2,1, scales 2,5,7 and 44 cuts. The −3/5 and 4/5 proof intervals exclude their rounded scores. The last reported ratio includes its score. |
| `witness_rank_ratio` | Constraint columns e₀ and e₀+2⁻³⁴e₁ in three dimensions. Both limits fail with a positive last ratio. Require `rank-ratio`. |
| `witness_condition` | Same columns with offset 2⁻²⁶. Only the condition limit fails. |
| `witness_unresolved` | Same columns with the exact dyadic value of the binary64 literal 1e−10. The reported ratio straddles the threshold. Ambiguity takes priority over condition. |

[controls.json](controls.json) registers **42 separate jobs**. Each entry
starts with the required producer suffix and expected outcome. Run one
workflow per exact ID, concurrently when ready, on the pinned Python
image with one CPU, one thread, 4 GiB and 900 seconds. From this directory
use the following command with a fresh output directory for each job.

```sh
python3 -B controls.py "$ID" "$WITNESS" "$OUTDIR"
```

Five unmodified controls must pass. Three passing variants check incoming
certified width, propagation of one extra 2⁻²⁸⁸ unit through R and the
inverse, and propagation from a widened inverse through its norm and κ.
The other 34 require their exact rejection labels. A path sets its last
element to the supplied value or deletes it when absent. Named mutations
change an independent input, insert a duplicate escaped key or move both
endpoints to a disjoint singleton. Every mutation first requires the
untouched baseline to pass. Input changes leave the raw bytes intact.
Passing mutations are control evidence only.

Require exit zero, a fresh `report.json` with `proof-control-only`,
matching expected and observed labels and matching source and file hashes.
Retain `witness.json`, `factor.json`, any `tested.json` and
`changed-factor.json`, plus failures and workflow logs. These are source
registrations. Numerical evidence, full B-FIT comparisons, map and
physical validation remain separate.
