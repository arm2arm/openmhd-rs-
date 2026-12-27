# Independent review of exact fit exports and adjoint receipts

27 December 2026 UTC. I reviewed `bc87365b4b6a545104b0fce2d33b6f86fc5395a6`
over `771d09039d28832db5c38847ab39e54c246ce887` against the
[previous findings](FIT_CORRECTION_REVIEW.md), [original review](FIT_REVIEW.md)
and [O1–O4, B9 and §11](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md).
Paths and line numbers below refer to `fit-comparison/` at the new commit.
I inspected source, archived records and download bytes only. I ran no
packet code, numerical checks, preflight or workflows.

## Decision

**Proceed with a fresh comparison preflight.** Once its successful receipt
and inventory have been independently pinned, **proceed with all 50 isolated
reducer controls** using the verified reference digests below. The three
export findings are resolved in source. I found no remaining blocker to
these jobs in either family. A receipt from the parent revision cannot cover
the new inventory. There is no control or candidate verdict yet.

| Family | Original controls | Added | Distinct references | Source decision |
| --- | ---: | ---: | ---: | --- |
| B-FIT | 22 | 10 | 12 | Physical zero offset, chart shape and exact gather covered |
| B-ADJOINT | 14 | 4 | 7 | Exact masses, fixed columns and prescribed RHS covered |

Use one REANA workflow per ID, ready cases concurrently, one CPU, one
native thread, 4 GiB and 900 seconds each. Keep the original image, wheel,
runtime and arithmetic settings. Archive failures as well as successes.

## Exact fields and the 14 new controls

- `owners.py:15–24,144–167` requires a rows(K) × 1 physical offset of
  rational zeros before applying E K on every successful mesh owner.
  The given and reverse records each undergo this check. Reverse comparisons
  also check offset parity.
  The nonzero diagnostic lift still has its own response and field checks.
  The A_z y coefficient at [22,0] on cube27 would add 3.6e−10 to B_x at
  h=1/4. It and the 1e−120 scalar intercept now fail `affine.nonzero`.
  Deleting the column fails `affine.missing`. Removing a coefficient or
  widening a row fails `affine.shape`.
- `reduce.py:35–51,103–111` keeps candidate floating tokens as Decimal
  through the range check. `common.py:27–60` compares exact numbers as
  fractions before rounding, excludes booleans and preserves typed JSON
  identities. Ordinary floating measurements still use binary64.
  `owners.py:53–65,91–95` requires a list of three exact chart coordinates
  and the entire exact gather. The string and short list fail
  `cell.chart.shape`. The unquoted decimal differing from −1/2 fails
  `xlo.chart` even though both round to the same float. The unit8 S[0,0]
  alias fails `real-owner gather`. `enclosures.py:158–162` checks square
  R and exact lower zeros before block error, giving `control.triangular`
  for the 1e−120 insertion at [1,0].
- `assembled.py:27–44,83–90,191–202` checks both full mass matrices
  against CellId-ordered volumes including off-diagonal zeros. It identifies
  fixed columns from exact submitted C or exactly coalesced literal entries,
  matches the frozen indices, and checks H rows and columns, D and the
  prescribed RHS. The fixed-D insertion fails `projection.D-to-norm.2.zero`.
  I located the four original dyadic entries in the downloads. They are
  S[0,0] = 1, bad RHS[2,0] = 2⁻²⁰, Ms[0,0] = Ma[2,2] = 1/8 in their
  respective cases. Adding 2⁻⁴⁰⁰ to each is checked before conversion to
  90 digits. The latter three route to `projection.fixed-rhs` and the two
  `mass.literal` rejections.

## Retained controls and failure routing

The first 36 IDs, order, inputs, mutations and rejection labels match
the parent registry. I traced each target to an archived field or a
fixture-only proof checkpoint. These are expected first failures.

| Original group | Count | Expected rejection routes |
| --- | ---: | --- |
| QR and nested verdict | 12 | Both [0,2] widenings must hit `control.precedence`. Leading and later positive pivots, scale positivity and inclusion, proof presence, width propagation to unit.0.0, vv positivity, inverse action and Z enclosures, and the attempt verdict each have a separate label. |
| Empty spaces | 4 | Missing, short and nonzero diagnostic matrices fail their own checks. A physical pass fails `candidate.verdict` first. |
| Owner evaluations | 6 | Ay, raw Bn, edge div A and corner phi hit the unit-scale submitted trace checks before aggregate error. The other mutations hit the chart and same-K derivative checks. |
| Projection | 9 | Erasing either small positive H diagonal or near D fails against its own column norm. Fixed H diagonal, off-diagonal and both RHS mutations keep their labels in the earlier literal guards. Near-as-active fails the norm classification. The paired H and D shifts fail their direct comparison. |
| Dense operators | 5 | The graded mass fails at the literal guard. The other four target derived CG, Kc, A rate and phi rate in that order of checks. |

The five paired mutations must first pass the individual block limits.
The opposite H and D shifts of 7.5e−13 at a unit diagonal separate them
by 1.5e−12. For the other four, the signs and indices agree with unit8.
C[10,6] is positive (about 0.2903), column zero has unit speed and
equal masses, phi[2] is −13/16, a[8] is −14/16 and speed[3] is 11/8.
Thus each changed derived entry moves against its submitted shift.
The QR, trace, parity, projection, adjoint and energy limits are unchanged.

`reduce.py:135–208` builds proofs only on a fixture copy and compares the
serialized baseline through the candidate decoder before mutation.
Dense baselines also compare the six sample vectors at 1e−45 and check
the spectral counts. Dyadic mutations require the specified original
value. The bare token must differ exactly, alias in binary64 and replace
one quoted occurrence. The digest covers the bytes actually decoded.
Only a labeled `Rejected` from the mutated comparison with the exact
registered reason succeeds. An unchanged digest, setup or baseline error,
parse failure, wrong reason, unexpected exception or accepted mutation
fails. Require successful workflow completion, `reducer-control-only`,
the baseline and mutant digests and both matching labels. Missing reports
and partial failure records cannot count as successes.

## Source and receipt bindings

The comparison tree is `07043963e7585418cf7773138c53e2c4312f40e8`.
All seven listed files match its inventory. The original 17-file inventory,
two design pins and `fit/` tree `9714fb888344f67f13356e0a903f7977a5a6433f`
remain those of `92dfb616d405f451a6ffa61abcbaaa955cdfe7b4`.

| Artifact | SHA-256 |
| --- | --- |
| Revised comparison SHA256SUMS | `cf65f5f62b9161f94330f52443da6813cbdc2f6fc558c3848fe180318f89fcd5` |
| negatives.json | `b6a47272af9bb1d0a3aa703e4258f0c714d2f67f5a3b8b15315780bc9dd24695` |
| Original fit SHA256SUMS | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |
| Original preflight.json | `67683f55aceb56455b547e30d086a95da10a8e395cc5c489cee565cdaaf132d1` |
| B-FIT.json | `a74d3767f09f02fd8c8191ef70b738b3c51906d428b9964a604892ab504f7f72` |
| B-FIT.tar.xz | `3eeb5293cb310e10be49a66260d9218aabfc977deb0c13cc5d543e0bbf2a4a28` |
| B-ADJOINT.json | `ff6948f612919d37a95a918368b4f9f057d503c4174e2b948c966c665fd07f67` |
| B-ADJOINT.tar.xz | `c3a0540db1f7f13fff06a4b2a6077cf9e0fece30bd144c5deecfdccb005bfbee` |
| 12 B-FIT control reference pins | `ea1caf23fd11a538405c193bfc9b19ec86e3940d1ca20f6a325356c6e490bcce` |
| 7 B-ADJOINT control reference pins | `96ee60dcaccf3e85d2bafaf5ed10352d92c16fe1ba790dc4ea523091340a5aab` |

The last two digests cover one line per distinct target in ASCII case-name
order, each containing the reference SHA-256, two spaces, original case
name and LF. Supply the individual reference hash from the verified index
to each job. Its workflow key uses the lowercase case name and run suffix.

I compared both indexes, all 902 B-FIT archive members and all 42 B-ADJOINT
members with the original downloads. Both archive digests and every workflow's
verdict, reference hash and receipt hash match. Preflight and all 235
cases record run 1 finished. I checked the workflow packet pins, contents,
wrapper commands and hashes, image and wheel, original preflight bytes,
downloaded result archive hashes, canonical input and successful result
bytes and actual reference digests. No failure member appeared.
Preflight ended at 09:18:03 UTC, before the first B-FIT creation at
09:18:27. The last B-FIT ended at 09:35:51, before the first B-ADJOINT
creation at 09:37:18.

All 172 physical mappings have one attempt and identical reference bytes
within each given/reverse pair. All 86 given-order records show admissible
fit audits, with 84 admissible constraint audits and two unconstrained
interior fits. In both damping variants on all three
meshes I matched the archived K blocks, C/G rows and diagnostic lift
fields and offsets to the corresponding given-order B-FIT owner records
by CellId. All six dense records say `map` with admissible projection.
Zero and active column controls say `admissible`, the bad RHS says
`zero-column-rhs` and the near column says `UnresolvedProjectionObservable`.
This checks recorded outputs and their provenance without recomputing them.

The reducer retains per-gate absolute and scaled errors, QR bounds and scale
ranges, recomputed CG, projection diagonals and classes, paired products,
both B9 derivatives, spectra and the separate smooth-field diagnostics.
The archived C/G/Kc near counts are 8/0/0 on both eight-cell meshes and
23/1/1 on cube27 in either damping variant. These are descriptive counts.
The full submitted proof, maps and candidate bytes must be archived with
the report because its diagnostics summarize them.

## Remaining scope

`reduce.py:61–111,210–249` binds both inventories, runtime, canonical
receipts, case and externally pinned reference. Pin the new comparison
inventory outside the payload before preflight. Preserve the three
original per-case JSON files together. The 50 controls exercise decoded
data, without testing a production exporter, the outer candidate wrapper
or reverse peer provenance. For real comparisons check the exact wrapper,
candidate build and arithmetic settings, plan epochs and map hashes,
and match each peer digest to its successful given-order comparison.
The dense jobs do not consume B-FIT receipts. Keep that dependency and
the O4 review explicit. Review every control outcome before candidate use.
No consistency, moving-mesh, M2d or wind-disc qualification follows.
