# Independent review of the revised fit and adjoint comparison

27 December 2026 UTC. Separate Codex source and receipt review of
`771d09039d28832db5c38847ab39e54c246ce887` against the
[original findings](FIT_REVIEW.md), [O1–O4, B9 and §11](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md)
and the frozen reference source. Line numbers refer to `fit-comparison/`
at that commit unless a different path is given.

## Decisions

**Proceed with the isolated negative controls after matching comparison
preflight and verified per-case reference receipts.** Each control first
has to pass its unchanged reference copy. I found no source blocker to
that experiment. I ran no numerical code, preflight or control.

| Family | Reducer controls | Candidate export |
| --- | --- | --- |
| B-FIT | 22 controls use 12 references. I verified the local receipt and archive bindings below. The new comparison preflight is still required. | **Hold for a focused correction.** The previous QR, zero-map and linear trace examples are covered. A nonzero physical affine offset can still evade the wall trace gate. |
| B-ADJOINT | 14 controls use seven other references. Require the reviewed B-FIT outcomes, first supports, maps and QR decisions before the adjoint references, then verify their receipts. | The original projection and derived-operator findings are addressed in source. **Keep candidate release conditional** on B-FIT, the control outcomes and enforcing exact input equality as detailed below. |

## Remaining export issues

1. **Physical affine offset can violate O3.** `owners.py:29–75,78–84`
   evaluates E K, L K and the basis actions with K alone. The physical
   `affine_offset` is compared to zero only as a coefficient block with
   the algebra tolerance. The original `fit/fit.py:158–174` distinguishes
   this homogeneous zero from its separate diagnostic lift.

   For an otherwise unchanged `fit-cube27-04-A-given` export, put
   `9e-11` in `affine_offset[22][0]`. Zero-based row 22 is the linear
   y coefficient of A_z in component-major P2. The coefficient is below
   the 1e-10 algebra floor. At h=1/4 it adds `3.6e-10` to
   `curl(A)_x = ∂y A_z − ∂z A_y`, including at the x-low wall with
   zero observations. Its normal magnitude exceeds the 1e-10 trace
   limit. All checked K maps, raw rows, baseline and diagnostic lift
   remain unchanged. The parity list at lines 148–149 omits the offset
   as well. Require the correctly shaped physical offset to be identically
   zero for this homogeneous profile and add this isolated mutation.
   Leave the nonzero diagnostic lift and existing tolerances intact.

2. **Exact fields can alias after precision conversion.** The contract
   admits rational and decimal strings (`README.md:101–113`).
   `common.py:33–51` converts them through Fraction to a 90-digit mpf
   before the equality tests for the owner gather, literal masses and
   prescribed fixed-column RHS (`owners.py:81`,
   `assembled.py:45–49,174–179`). For example, a string representing
   `(2^380+1)/2^400` with the integers written out differs from the bad
   RHS literal `2^-20` by `2^-400`. At working precision it rounds to
   that same literal. The registered `bad-rhs-altered` shift is much
   larger and should still be detected. Compare the encoded inputs to
   the exact rational literals before mpf conversion for fields promised
   exact, or explicitly restrict these fields to round-tripped binary64.
   This affects wire equality, without changing the O4 threshold or the
   structural-zero classification.

3. **Minor shape issue.** `owners.py:48–50,69–72` iterates the chart
   without requiring a JSON array. A cell chart supplied as the string
   `"000"` enumerates three zero characters and passes the numeric check.
   Require a list of exactly three entries before comparing fractions.

These are source counterexamples. A follow-up should preserve the original
packet, pin the revised comparison inventory, and repeat matching preflight
and affected controls. Keep the results for each revision distinct.

## Disposition of the four original findings

**1. QR decisions and evidence.** `enclosures.py:66–100,102–223`
reconstructs the candidate decision in the original order of precedence,
with uncertainty first, then rank ratio, condition and admissibility.
Widening the first ratio to [0,2] now fails `control.precedence` for
both the condition and rank-ratio controls. Parent and nested verdicts
must agree. Input columns come from the frozen rational rows and weights.
The replay preserves the O1 reciprocal and two square roots, identity
ties, beta signs, completion signs, triangular zeros and positive diagonals.
The submitted proof checkpoints propagate their widths through
normalization, reflectors, Z, reduced columns, inverse actions and norms.
The reported scale intervals must cover the proof sizes and observed
scales. Final ratio and condition bounds must cover the archived audit,
the propagated proof and rounded metrics from the submitted R. The gates
remain ρ ≥ 1e-10 and κ_F ≤ 1e8.

The proof reuses the frozen `fit/audit.py` arithmetic. Its separate
binary64 path follows the replay values at each cut. A measured R, Z or
scale may also lie within the witness interval under `Proof.point`.
The export cannot establish that the compiled solver actually used these
operations, epochs and maps. Retain the candidate source, build, rounding
settings, plan and map hashes, and independently inspect the export path.

**2. Empty spaces and same-owner traces.** `owners.py:106–149` checks
support attempts, exact identities and dependency records, physical
rejection and the required zero matrix with its dimensions. It rebuilds
the chart and each value, derivative, curl, divergence or gradient from
the submitted K. The submitted and rebuilt wall rows and their basis
actions receive separate unit-scale tests on every incident plane.
The gather, KJ subtraction/restoration, transpose and diagnostic lift
are cross-checked. This closes the missing diagnostic and whole-block
trace examples for the linear part. The affine issue above remains.

**3. Projection.** `assembled.py:12–72` adds repeated literal entries
before squaring. It compares H's diagonal, D and the independent column
norms to each other and to the reference at each positive column's own
1e-12 relative scale. Erasing H alone at either `2^-48` or `2^-46`
therefore fails. Fixed rows and columns require exact zero H and D.
The prescribed bad RHS is distinguished from a valid zero RHS. Each of
the three diagonal sources independently yields the active, fixed and
near sets at `1e-14 max(D)`, with screening one. Opposite shifts of
7.5e-13 in H and D exercise their direct disagreement.

**4. Adjoint and cleaning.** `assembled.py:75–197` reconstructs C, G
and D_LS from coefficient blocks, checks the extension after coalescing,
and uses actual repeated masses for the transpose, projection and
`D_clean = −Ms^-1 Gᵀ Ma`. It recomputes CG, Kc and both rates from
the submitted operators and frozen B9 probes. Both rate pairs enter the
damping identity with measured and frozen scales. Pairings keep both
Cauchy scales. The reports retain spectra, diagnostic kernel counts and
the six separate smooth-sample errors/actions.

The paired shifts have identifiable effects. In unit8, C[10,6] couples
the lower corner to mask 011 through the positive z derivative of A_x.
It is `36/(√3 Z_A)`, so the G shift reinforces the opposite submitted
CG shift. The Kc mutation uses equal volumes and speed one in column zero.
For the two rate mutations the affected probes are `phi[2]=−13/16`
and `a[8]=−14/16`, with `c_h[3]=11/8` for the latter. The shifted
derived rates move opposite to the submitted changes. The workflow must
still demonstrate the precise first rejection in each case.

## Immutable inputs and receipt evidence

The original `fit/` tree remains `9714fb888344f67f13356e0a903f7977a5a6433f`
from `92dfb616d405f451a6ffa61abcbaaa955cdfe7b4`. Its two pinned design
documents are unchanged. The comparison tree is
`952c179880d3f25d12223ea27f6560564d2db74e`. All seven comparison file
hashes match its inventory.

| Artifact | SHA-256 |
| --- | --- |
| Original fit inventory | `4b4a48cd01d5ed91272d2bdf36b4d6ba0e5925c0d01897bceeb4fc05737f1400` |
| Comparison inventory | `56f1d0c2f495477692bdb39b052cfccc7d07befd8824a633068213a47a92777f` |
| Original preflight receipt | `67683f55aceb56455b547e30d086a95da10a8e395cc5c489cee565cdaaf132d1` |
| Pure Python mpmath 1.3.0 wheel | `a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c` |
| Original image | `aebd7911df9e1e97ad67d15f4c32ab23996000282183fad3bf7a480756522bd7` |
| Twelve B-FIT reference pins, ordered as described below | `ea1caf23fd11a538405c193bfc9b19ec86e3940d1ca20f6a325356c6e490bcce` |

I inspected the local preflight and the 12 distinct B-FIT reference
downloads named by `negatives.json`. All 13 recorded run 1 finished,
with matching packet, image, wheel, source, wrapper and output hashes.
The preflight identifies CPython 3.11.6, x86_64 and the Python backend.
Each reference archive contains the canonical input and successful
result bytes bound to that receipt, the expected record and verdict,
and the digest of the actual reference bytes. No failure file appeared.
The last table entry hashes the concatenation in ascending ASCII case
name order of `reference_sha256`, two spaces, case name and LF, one
line per distinct B-FIT reference. This is a receipt check only. I did
not assess the numerical outputs or verify the seven adjoint archives.

`reduce.py:58–97,159–230` binds both inventories, the runtime and
canonical preflight receipts, and requires the externally pinned
per-case reference digest. Stage the three files from inside the
archive's `outputs/` directory. Only the fixture copy may synthesize QR
proofs. The ordinary baseline must pass before mutation, paired shifts
must pass their individual block checks, and only the named rejection
counts. Exceptions and missing reports cannot establish success.

Use one REANA workflow per mutation, ready cases concurrently, one CPU,
one native thread, 4 GiB and 900 seconds each. Pin the new comparison
receipt externally. Retain baseline and mutant hashes, labels and
workflow outcomes. Candidate runs additionally require the corresponding
build preflight, reviewed references and control results, and matched
given-order peer provenance for reverse cases. Neither the controls nor
a successful algebra comparison establish convergence, moving-mesh
stability, M2d acceptance or wind-disc qualification.
