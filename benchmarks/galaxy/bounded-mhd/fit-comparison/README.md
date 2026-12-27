# B-FIT and B-ADJOINT comparison policy

**Author revision for independent review. No execution or numerical verdict.**
This directory addresses findings 1–4 in `FIT_REVIEW.md` at
`553533ab3fa363671369184883c5e07ae729f7ab` and the three export issues in
`FIT_CORRECTION_REVIEW.md` at `9a0218abba7bbc29c25107f60b2ec3e0ad37270e`.
It replaces only the prospective comparison command in the
[original packet](../fit/README.md). The reference workflows, measurements
and [limits](../fit/freeze.json) remain unchanged.
These are dimensionless stationary conducting slip boxes at time zero with
no imposed mean, fluid EOS or evolution.

| Frozen input | Identity |
| --- | --- |
| Original packet commit | `92dfb616d405f451a6ffa61abcbaaa955cdfe7b4` |
| Git tree of `fit/` | `9714fb888344f67f13356e0a903f7977a5a6433f` |
| SHA-256 of `fit/SHA256SUMS` | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |
| Registry | [225 B-FIT and 10 B-ADJOINT cases](../fit/cases.json) |
| Comparison inventory | [SHA256SUMS](SHA256SUMS), pinned externally along with the comparison commit |
| Reducer controls | [50 individual mutations](negatives.json), 32 B-FIT and 18 B-ADJOINT |

This revision retains the 36 controls at `771d09039d28832db5c38847ab39e54c246ce887`
and appends 14 isolated cases. The original comparison inventory digest
`56f1d0c2f495477692bdb39b052cfccc7d07befd8824a633068213a47a92777f`
identifies that earlier revision. Use a fresh comparison preflight and keep
the receipts and outcomes separate. The 12 distinct B-FIT and seven distinct
B-ADJOINT reference inputs are unchanged.

## Workflow contracts

These are **later REANA payloads** run from this directory. Use a clean,
read-only repository layout including the two specification files pinned in
`fit/freeze.json`. Stage input files and a writable, fresh output path.
Use the original Linux image digest, CPython build, pure Python mpmath 1.3.0
artifact and machine type. Keep 90 decimal digits, 120-digit directed interval
arithmetic and 65-digit packed diagnostics. Request one CPU, one native thread,
4 GiB and 900 seconds per workflow. Archive image, source, executable, library
and receipt hashes, workflow ID, completion status, resource use and outputs
including failures. No client, submitter or reference generator is included.

1. Independently review this inventory and policy. Require the original
   successful fit preflight and its externally reviewed receipt SHA-256.
   The new preflight verifies both inventories and the pinned documents,
   imports both module graphs, checks the runtime, and matches the original
   canonical receipt bytes. The old comparator is imported by the original
   preflight only. No reference case is run. Execute once on REANA.

   ```sh
   sha256sum --check SHA256SUMS
   python3 -B reduce.py preflight fit-preflight.json "$FIT_RECEIPT_SHA256" comparison.json
   ```

   The new receipt has exactly `schema=openmhd-fit-comparison-v1`,
   `comparison` (this inventory's SHA-256), `fit` (original receipt object)
   and `fit_receipt_sha256`. Externally pin its bytes and check workflow
   success before any dependent job. Every dependent command repeats the
   inventory and runtime checks and requires the same receipt and digest.

2. Use **existing reviewed numerical references**. For each job,
   `reference-dir/` must contain the original `input.json`, `result.json`
   and `reference.json` for exactly the selected case, with no `failure.json`.
   Supply the externally reviewed per-case SHA-256 of `reference.json`.
   The reducer reconstructs the exact original canonical input and successful
   result bytes from the receipt, case record, input digest, expected verdict,
   reference digest and `reference-only` status. Never substitute a digest
   read from the untrusted result. Reference hashes and receipts are external
   inputs, absent from this source change.

3. Run **one workflow per negative ID** in [negatives.json](negatives.json).
   Use the reference for that entry's `case`. Submit ready cases concurrently.
   For example, each of these commands belongs in a separate workflow with
   its own matching reference and fresh output.

   ```sh
   python3 -B reduce.py control condition-cannot-hide-uncertainty comparison.json "$COMPARISON_SHA256" reference-dir "$KAPPA_SHA256" report.json
   python3 -B reduce.py control near-H-erased comparison.json "$COMPARISON_SHA256" reference-dir "$NEAR_SHA256" report.json
   ```

   A control first compares an in-memory copy of the reference through the
   regular comparison path. Only this fixture builder may generate missing
   QR proof records. It additionally checks the full adjoint fixture's
   recomputed sample vectors against the archived ones at the internal
   `1e-45` tolerance and verifies diagnostic counts on the unchanged copy.
   The unchanged copy and mutant pass through the same candidate JSON
   decoder. A `path` entry replaces one value using `set` or `dyadic`,
   or deletes it when both are absent. A `dyadic` pair [e, d] requires
   the original value 2ᵉ/2ᵈ and writes the rational string (2ᵉ+1)/2ᵈ
   with both integers expanded in decimal. A `bare` entry inserts the
   supplied decimal as a raw JSON number, after checking that its rational
   value differs while its binary64 value coincides. The mutant digest is
   taken over the actual data bytes supplied to the decoder.
   `shifts` entries are [field, row, column or null for a vector, scaled delta].
   Each of those blocks must independently remain inside its reference gate.
   Only the exact named rejection from the mutated comparison succeeds.
   A failed baseline, different rejection, exception, missing input, unchanged
   mutation or accepted mutant fails the workflow. Review all control reports
   before using this reducer for the family.

4. After the corresponding build, reference and control gates, run **one
   comparison per candidate case**. The first argument after `compare` is
   an exact registry key. Reverse order requires the matching given-order
   candidate, validated against the same canonical measurements before parity.
   Omit `--peer` for all other cases. Match the archived peer hash to its own
   successful comparison externally. Example payloads follow.

   ```sh
   python3 -B reduce.py compare fit-cube27-04-A-reverse comparison.json "$COMPARISON_SHA256" reference-dir "$REVERSE_SHA256" report.json reverse.json --peer given.json
   python3 -B reduce.py compare adjoint-graded8-variable comparison.json "$COMPARISON_SHA256" reference-dir "$ADJOINT_SHA256" report.json candidate.json
   ```

Preserve the family dependencies. For B-ADJOINT references the reviewer
requires successful reviewed B-FIT references, expected failures, first
supports, maps and QR decisions. B-ADJOINT candidate work requires B-FIT
and O4 review. Workflow success, family completeness, candidate provenance
and release decisions remain external. Stop escalation on a failed gate.

### Additional isolated controls

The names below are individual `reduce.py control` IDs. The referenced case
for each ID is pinned in [negatives.json](negatives.json).

| IDs | Target and required rejection |
| --- | --- |
| `affine-wall-normal` | On `fit-cube27-04-A-given`, coefficient [22,0] of the physical offset is 9e−11. This y coefficient of A_z adds 3.6e−10 to raw B_x at h=1/4. Reject at `affine.nonzero` before evaluating K alone. |
| `affine-missing`, `affine-short`, `affine-wide-row`, `affine-tiny-phi` | Missing column, deleted coefficient, two-entry row and a nonzero scalar intercept of 1e−120 fail the corresponding affine presence, shape or exact-zero check. |
| `chart-string`, `chart-short-list`, `chart-bare-alias` | Reject the string `"000"` and a two-entry list at `cell.chart.shape`. Reject a decimal token rounded to −1/2 at `xlo.chart`. |
| `gather-rational-alias`, `lower-R-nonzero` | Adding 2⁻⁴⁰⁰ to a unit gather entry or inserting 1e−120 below the QR diagonal violates exact structure. |
| `bad-rhs-rational-alias` | In `control-column-bad-rhs`, (2³⁸⁰+1)/2⁴⁰⁰ differs from the prescribed 2⁻²⁰ by 2⁻⁴⁰⁰. Require `projection.fixed-rhs` even though both round to the same working value. |
| `scalar-mass-rational-alias`, `vector-mass-rational-alias`, `fixed-D-roundoff` | Perturb each unit8 mass separately by 2⁻⁴⁰⁰ or set the fixed diagonal to 1e−120. Require `mass.literal` or `projection.D-to-norm.2.zero`, respectively. |

## Candidate JSON

The root has exactly `case` (registry key), `manifest` (original **fit**
inventory SHA-256 above) and `data`. Use measured values in the reference
orientation and shapes. Matrix rows are nested lists, including N×1 columns.
Vectors explicitly identified below are flat lists. All indices are zero-based.
Use finite JSON numbers in binary64 range, integers, decimal strings or
rational strings for numeric fields. QR endpoints are finite decimal
**strings**. Literal nonfinite decision injections come only from the frozen
controls. Duplicate keys, nonfinite JSON numbers, nonzero JSON floats rounded
to zero, booleans as numbers, ragged shapes and inexact identifiers are invalid.
Additional reference-only diagnostics within `data` do not supply a measurement
or affect the decision. Rejected fits cannot supply extra physical outputs.

For exact numerical fields, compare the rational value of the original
decimal token, integer or string before any working-precision rounding.
This covers the entire gather S, both volume matrices including all
off-diagonal zeros, physical offsets, diagnostic zero maps, charts,
strictly lower R entries, structural zero columns, their H rows and
columns, diagonal D and prescribed fixed-column RHS. JSON metadata and
indices retain type-sensitive identity. Ordinary measured JSON floats keep
the original binary64 interpretation. All numerical tolerances are unchanged.

The following measured fields are required where applicable. `data.verdict`
always equals the registered expectation, including for typed rejections.

| Subject | Required data |
| --- | --- |
| B-FIT owner | `target, literal, raw_hash` and `constraints.{identities,retained,dependencies,dimension}` exactly. |
| Owner or graph support | `attempts` in order with the reference presence and values of `rings,radius,ids,rank,reason,M,W_squared,audit`. `W_squared` is a vector. Early diameter/opposite guards provide `reason` instead. |
| Empty space | `diagnostic_zero_K` with the exact reference dimensions and every entry exactly zero, together with physical `BoundaryResolutionUnresolved`. |
| Successful support or owner | `K,Kt,W`. Owner maps additionally require `S,operator,operator_t,affine_offset`, `baseline.{KJ,centred,restored,owner_K,owner_Kt}` and `diagnostic_lift.{K,Kt,offset,field,field_offset}`. |
| Successful owner sites | `evaluations[site].d` (JSON list of exactly three exact coordinates) and `.maps.{value,derivatives,curl,div}` for A or `.maps.{value,derivatives,grad}` for phi. Include the cell and every nonempty subset of incident planes under the reference keys. |
| L or reduced controls | `audit` is a single QR factor below. L also supplies `retained,dependencies`. Successful reduced controls supply `inverse`. Decision injections supply only `verdict`. |
| Projection controls or full-case `projection` | `H,diagonal,rhs,active,fixed,near,screening,verdict`. The diagonal is a vector. The RHS is a column. |
| Full B-ADJOINT | `ids,Ms,Ma,C,Ct,G,Gt,D_clean,D_LS,CG,Kc,projection`, `B9.{adot,phidot}`, `extension.{transpose,diagonal}` and both `K_A,K_phi` with `offsets,K,Kt,lift,lift_t,lift_offset`. `K_A` also supplies `lift_diagonal`. Both extra diagonals are vectors. |

### QR proof records

Each attempt's `audit` contains `verdict`, `constraint` (null for no
constraints), and `fit` unless constraint failure terminates the attempt.
A completed factor contains `verdict,pivots,scores,beta_signs,R,rho,kappa_F,proof`.
Constraint factors also have `null_signs,Z`. Reduced factors also have
`scales` (vector) and `scale_bounds`. Use the original score encoding
`[[identity,binary64_hex],...]` per step in transient column order.
`rho` and `scale_bounds` are ordered lists of endpoint pairs. `kappa_F` is
one pair. The zero-scale injection emits only its factor verdict. Exact
support rank failures precede QR.

The extra `proof` field is a dictionary from the following literal key
patterns to `["lo","hi"]`. Substitute decimal indices without padding.
For a factor with m rows and n columns, i and j are row/column indices as
indicated. Use all listed keys, without extras. Intervals enclose the exact
fixed-branch expressions. Keep the rounded score path separate as in
[the immutable audit](../fit/audit.py). Reporting final bounds alone is
insufficient.

| Keys | Expression and range |
| --- | --- |
| `size.j`, `unit.j.i` | Pre-pivot column norm and normalized entry for every j < n, i < m. Use retained row order for the constraint columns and completion order for the reduced columns. |
| `tail.i`, `vv.i`, `tau.i` | Winning tail norm, reflector vᵀv and 2/(vᵀv) at step i < n. |
| `R.i.j` | Positive-diagonal triangular factor, 0 ≤ i ≤ j < n. |
| `Z.i.j` | Sign-canonical completion for constraint factors only, i < m, j < m−n. |
| `inv.i.j` | Every inverse entry for i,j < n, including zeros. Solve in ascending j, descending i with ascending inner sums. |
| `norm.R`, `norm.inv` | The two Frobenius norms, column-major scans. |

[enclosures.py](enclosures.py) starts from the immutable rational L, M,
squared weights or literal control rows. It replays the specified elementary
operations between checkpoints with the original directed arithmetic. Every
submitted interval must contain the derived interval, and its **full width**
feeds later operations, including Z in the reduced factor. Required positive
divisors exclude zero. The submitted scales, R and Z must match the rounded
path or lie inside the respective proof intervals and pass the reference
comparisons. Final bounds must enclose the original audit, propagated proof
and rounded metrics from the submitted R. Positive diagonals, triangular
zeros, signs and permutations are checked separately.

The per-pivot decisions reduce in order of precedence
`BoundaryQRDecisionUnresolved`, `rank-ratio`, `condition`, `admissible`.
The reduced result must match both the declared and frozen decisions.
The gates remain ρ ≥ 1e−10 and κ_F ≤ 1e8, with ambiguity rejected.
The witness verifies a submitted derivation under this arithmetic profile.
Production code, its export path, rounding settings and consistency with
the actual compiled implementation still require independent review.

## Gates and report

[owners.py](owners.py) first requires a physical `affine_offset` of shape
rows(K) × 1 with identically zero entries for every successful mesh owner.
This homogeneous O3 condition applies independently to both input orders,
and offset parity is recorded. The nonzero diagnostic lift and its offset
retain their separate checks. The reducer rebuilds the physical chart from
the frozen owner centroid, h and incident face centroids, then applies each
physical evaluator to the submitted K. It checks submitted and rebuilt maps
and their actions on all basis columns, KJ restoration, owner gather,
transpose and lift.
Each tangential A, raw normal curl, div A and phi trace is tested separately
on every incident plane, including edge and corner subsets. Raw L K is
checked directly. Prescribed zero rows have unit scale and tolerance 1e−10.
Other wall blocks use 1e−10. The cell/basis algebra limit is
max(1e−10, 64·2⁻⁵²·condition), using the larger accepted reference upper
condition bound. Baseline, parity and transpose checks use 1e−12.

[assembled.py](assembled.py) reconstructs C, G and D_LS from global K
blocks, verifies literal masses and both transposes, and independently
checks the volume adjoint, CG, Kc and both frozen-probe B9 rates. It checks
the measured and reconstructed energy derivatives against damping using
the sum of the three absolute terms. Pairings use the sum of Cauchy products.
Both retain the original frozen-scale check as well. Denominators must be
positive. Adjoint and energy limits remain 1e−12.

Projection controls coalesce literal entries **before squaring**, with unit
mass and the prescribed RHS. Full cases use submitted C, actual Ma and the
frozen transpose probe. H=CᵀMa C, its diagonal, the submitted D and direct
column norms are checked at each nonzero column's own relative scale of
1e−12. Structural zeros require exact zero H rows/columns, D and the prescribed
RHS, including the deliberate bad-RHS rejection. Classify independently
from direct norms, H and D. Positive entries below 1e−14 max(D) reject.
Screening stays 1. For example, erasing H[2,2] alone must fail for both
2⁻⁴⁸ and 2⁻⁴⁶. The paired-shift controls also test discrepancies hidden
by isolated block comparisons.

Every output is a new canonical ASCII JSON file with a trailing newline.
An ordinary report includes `action,id,case,family,verdict,receipt`,
`receipt_sha256,input_sha256,result_sha256,reference_sha256,candidate_sha256`,
optional `peer_sha256`, `errors,diagnostics,status`. Each numerical gate
records absolute error, scale, scaled error and limit. The default block
scale is max(1, maximum absolute reference entry). QR summaries retain
bounds and scale ranges. Full-case diagnostics include the recomputed CG,
projection classification and diagonals, pairing and energy terms, singular
spectra and near/left/right counts for C, G and Kc, and separate vectors
`G_error,D_clean_error,D_LS_error,C_error,C_G_phi,C_analytic_grad` from the
frozen analytic sample. Singular counts at 1e−14 are descriptive.

A completed comparison has status `case-comparison-only`. Controls have
`reducer-control-only`, replace candidate provenance with `baseline`
(including its data digest), `mutant_data_sha256`, `expected_rejection` and
`observed_rejection`. Comparison errors exit nonzero and retain the partial
report with `status=failed`, exception and reason. Startup, inventory,
preflight or file errors may leave only workflow logs. Never treat a missing
report or failed workflow as success. These checks cover one algebra case at
a time. No convergence, moving-mesh, M2d or wind-disc qualification follows.
