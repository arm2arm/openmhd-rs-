# Independent review of the B-FIT and B-ADJOINT comparison controls

27 December 2026 UTC · Evidence at `7f01c6e9c02cc052b012fe304c5d28d71892bece`,
including the archive added in `712b65693d537429417bdba6330b5f181350f876`.
I inspected Git objects, source, archived bytes and reported values only.
I ran no project code, solver, tests, builds or workflows.

**Start the serial, fixed-geometry, non-evolving B-FIT candidate and its
exporter.** All 50 archived reducer controls meet their registered outcomes.
**Hold candidate comparisons and release.** The controls exercise decoded
reference copies. The compiled path, failure exports, workflow provenance
and reverse-order comparisons need the checks below. B-ADJOINT candidate
work remains downstream of reviewed B-FIT candidate results and O4 review.

## What the archive establishes

I matched the `source` field to `bc87365b4b6a545104b0fce2d33b6f86fc5395a6`,
both Git trees to [the prior review](FIT_EXACT_REVIEW.md), all seven
comparison and 17 fit inventory members, and both design pins. The first
36 [registry](fit-comparison/negatives.json) entries match `771d0903` in
order and content. The other 14 are the reviewed exact-field additions.

| Artifact | SHA-256 |
| --- | --- |
| [Control archive](records/controls.json.xz) | `0882409e180b02d1c53fceec7b73712345dfc56acacf101d6f8c92616a9596bd` |
| [Replay source](control_report.py) | `f03521aca72f2186b2ab7d2171f7c992eb99d12a2fec9ce13ea0ac216bcfa3a7` |
| Comparison inventory | `cf65f5f62b9161f94330f52443da6813cbdc2f6fc558c3848fe180318f89fcd5` |
| Comparison preflight output | `07a7882c3f770d7a5d2431d26fb23eaa26592a4191f85a792a4a312688cd9531` |
| All 50 report outputs | `2153ab1f4c13b49d272f15b4b786fd289a8d7fb389638f6bb4cfcb08f3dc27ac` |

The last digest covers one ASCII line per report in sorted workflow-key
order, each containing the output SHA-256, two spaces, full key including
`.1`, and LF. There is exactly one `om-fitck-cf65f5f6-<lowercase-id>.1`
per ID plus the preflight. All 51 receipts end in `complete` and agree
with their script digest, the inventory and seven file checks, wheel pin,
Python 3.11.6, 4 GiB memory limit and canonical output bytes. Preflight
ended at 09:49:11 UTC. Control receipts span 09:50:00–09:54:12 UTC.
Every report embeds that same preflight and digest. Its nested fit receipt
matches both archived original preflights byte for byte after canonical
encoding, including the fixed epochs, x86_64, pure Python mpmath 1.3.0
and six one-thread settings.

Beyond [the replay](control_report.py#L15-L61), I matched the two index
and archive digests and both distinct-target pin lists to FIT_EXACT_REVIEW.
The 902 and 42 reference members cover exactly the expected files. All
235 canonical inputs and successful `reference-only` results match the
registry and preflight, with matching indexed verdicts, reference hashes
and receipt hashes. For **each** control I matched all three report hashes
for input, reference and result to those actual files, along with ID, case,
family, verdict, action, baseline status and both rejection labels.

| Family | Distinct references | Original + added | Named rejection by error limit | Other named rejection |
| --- | ---: | ---: | ---: | ---: |
| B-FIT | 12 | 22 + 10 | 5 | 27 |
| B-ADJOINT | 7 | 14 + 4 | 8 | 10 |

All 5,272 recorded baseline errors have positive scales and pass their
limits. The 19 targets each have one consistent baseline including its
diagnostics. All 50 mutant digests are distinct and differ from their
baselines. Of 864 recorded mutant errors, 13 exceed their limits, exactly
one per affected report and always at the registered label. The remaining
37 reports stop at structural or decision checks.
[The control path](fit-comparison/reduce.py#L170-L208)
requires the precise `Rejected` label after a successful serialized baseline.
Only fixture copies receive generated QR proofs. This accounts for 28
B-FIT baseline digests differing from reference bytes. The other four
and all 18 B-ADJOINT baselines match their reference digests.

## Routes checked

- **B-FIT, 32.** The original 12 QR and attempt checks cover uncertainty
  precedence over each failure, both pivot positions, scale positivity
  and inclusion, proof presence, propagated width, reflector divisor,
  inverse, completion and nested verdict. All 44 baseline factor summaries
  match the recorded bounds and decisions. Four empty-space cases enforce
  the shaped exact zero map and physical rejection. Six owner cases catch
  the wrong chart, inconsistent derivative and four individual traces
  (tangential A, raw normal curl, edge div A, corner phi), each trace at
  1.01e−10 against 1e−10. The ten additions cover five physical offset
  faults, three chart shape/token faults, the exact gather and lower R.
  The 9e−11 A coefficient and 1e−120 scalar offset both fail before E K.
- **B-ADJOINT, 18.** Nine original column controls and two additions cover
  H and D erasure, fixed entries and RHS, near classification and H/D
  disagreement. Erasing H at either 2⁻⁴⁸ or 2⁻⁴⁶ gives unit relative error
  at that column. The remaining seven cover graded and aliased masses,
  CG, Kc and both B9 rates. All five paired shifts pass both isolated
  1e−12 checks and fail their respective derived checks. Seven dense
  baselines on three targets retain the spectral counts and 42 sample
  checks below 1e−45. The largest reported relative D versus direct norm
  difference is below 2.48e−65. These are copy checks, with no spatial
  accuracy or energy-evolution verdict.

## Implementation boundary and remaining gates

1. Implement [O1–O3 and O2a–b](../../../docs/galaxy/BOUNDARY_MHD_SPEC.md#7-boundary-reconstruction-ghost-observations-and-corners)
   on the frozen cuboids and graph controls. Use the volume centroid,
   incident target planes only, central and unique real owners in CellId
   order, inclusive (rings, radius/h) trials (2,4), (4,6), (6,8), cap 256,
   diameter/h ≤ 8 and opposite-wall rejection. Keep the free intercept,
   P2 A and phi with P3 scalar corners, six/two surplus rows and explicit
   diagnostic spaces. Use exact rational dependencies on dyadic offsets.
   Normalize retained constraints, then scale the reduced columns of
   √W M Z. Preserve the deterministic binary64 pivots, signs, ties,
   unscaling and outward proofs through Z, R, inverse solves and norms.
   Require every ρ ≥ 1e−10 and κ_F ≤ 1e8 for both factors. Reject
   unresolved decisions. Restore KJ and gather
   before transpose, separate the diagnostic lift from the exactly zero
   physical offset, and use one K for cell and wall evaluations.
2. **Check the failure export explicitly.** [owners.py lines 120–149](fit-comparison/owners.py#L120-L149)
   restricts rejected keys only at the data root. For example, an extra
   `attempts[0].K` on `support-cap-A` escapes the listed presence checks.
   The controls do not establish that a failed attempt exposes no usable
   map. Use typed failures with no physical map and check allowed nested
   fields in the adapter or an independent schema check. Retain the
   required diagnostic zero map. If changing the pinned reducer, review
   and pin its replacement and repeat its preflight and controls first.
3. **Close provenance before comparison.** The archive stores hashes for
   packets and scripts, without their bytes, scheduler status or image
   records. The packet hash has no receipt line. `max 100000` establishes
   no CPU quota. Reconcile all 51 keys against retained finished workflows,
   packet and wrapper bytes, image and resource declarations. Baseline
   proof and mutant bytes cannot be reconstructed from their digests alone.
   Independently review and preflight the candidate build, rounding and
   contraction settings, actual plan epochs, map hashes, proof generation
   and exact `case,manifest,data` wrapper. Pin the **fit** manifest in
   that wrapper and the comparison preflight separately.
4. Require all **225** independent B-FIT exports and comparisons under
   [the revised policy](fit-comparison/README.md), including 172 physical,
   17 diagnostic, 24 support and 12 algebra cases. All 86 reference pairs
   are byte-identical on first support. Bind every reverse peer hash to
   its successful given export and verify genuine input reversal. Keep the
   thin graphs' outer resolution failure, attempt reason `condition` and
   nested `rank-ratio` distinct. Keep the condition-scaled algebra gate,
   1e−10 raw traces and 1e−12 baseline, order and transpose gates.
   Use separate REANA workflows per case and phase after prerequisites,
   ready cases concurrently, one CPU/thread, 4 GiB and 900 s each.
5. The ten B-ADJOINT cases require the actual reviewed owner maps and
   external B-FIT dependency. Check coalescing, actual masses, unprojected
   G, D_clean = −Ms⁻¹GᵀMa, H = CᵀMa C, fixed zero corrections and RHS,
   the 1e−14 near-column rule, screening one, and 1e−12 adjoint and
   frozen-metric B9 limits. Keep spectra and CG separate from consistency.
   B-MMS, B-GAUGE, B-CLEAN, moving stages and galaxy qualification remain
   open. No wall, M2d or production release follows.
